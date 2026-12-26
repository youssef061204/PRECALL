"""Write what the site reads: one JSON file per car, plus the list of cars.

car file    cases (faults), a sample of complaints, bulletins and recalls, each with a vector so
            the visitor's browser can match a question against them without sending it anywhere
"""
import base64
import datetime as dt
import json
import re

import numpy as np
import polars as pl

from . import text
from .db import sql

SAMPLE, PER_CASE, TEXT = 240, 30, 600
BULLETINS = 240                    # most kept per car: those tied to a fault, free repairs, then the newest
LEAST = 4                          # complaints a case needs, on this car, to be shown
LINK = 0.40                        # case-to-bulletin similarity needed to show them together
LINK_RECALL = 0.36
FREE = (r"(?i)customer satisfaction program|extended (?:warranty|coverage)|(?:warranty|coverage) (?:extension|is extended|has been extended)|"
        r"extend(?:s|ing|ed)? (?:the |its )?(?:[a-z-]+ ){0,4}(?:warranty|coverage)|special coverage|free of charge|no (?:charge|cost) to|"
        r"customer support program")
CAMPAIGN = r"(?i)(?:service|satisfaction|improvement|support) (?:campaign|notification|program)|emissions? recall"      # counts when the text opens with it
DENY = r"(?i)incentive|\bexpired on|prior to sale|job aid|labor time|claim(?:s|ing)? (?:guide|procedure|submission)|warranty (?:bulletin|policy|manual)|per TSB|previously released recall|no longer (?:active|eligible)|dealer stock|delivery stop|stop sale|chassis advisory|conducting a study|document revision"
FORD = r"^\d\d[BMN]\d\d"          # Ford's own numbers for programs that pay for a repair without a recall


def slug(vehicle_id):
    make, model, year = vehicle_id.split("|")
    return re.sub(r"[^a-z0-9]+", "-", f"{year} {make} {model}".lower()).strip("-")


def pack(vectors):
    """Unit rows as 8-bit integers, base64."""
    return base64.b64encode(np.clip(np.round(np.asarray(vectors, np.float32) * 254), -127, 127).astype(np.int8).tobytes()).decode()


def pack4(vectors):
    """Unit rows as 4-bit integers, two to a byte, base64. The browser divides by each row's length, so only the shape matters."""
    v = np.asarray(vectors, np.float32).reshape(-1, 256)
    q = np.round(v / np.maximum(np.abs(v).max(1, keepdims=True), 1e-9) * 7).astype(np.int8) + 8
    return base64.b64encode((q[:, 0::2] | q[:, 1::2] << 4).astype(np.uint8).tobytes()).decode()


def trim(bulletins, vectors, centres):
    """Drop near-copies (the same text sent to several audiences) and, on cars with hundreds, the least useful."""
    said = bulletins["summary"].str.to_lowercase().str.replace_all(r"[^a-z]+", "").str.slice(0, 160)
    keep = bulletins.with_row_index("i").with_columns(said=said).unique("said", keep="last", maintain_order=True)["i"].to_numpy()
    if len(keep) > BULLETINS:
        near = (vectors[keep] @ np.stack(centres).T).max(1) if len(centres) else np.zeros(len(keep))
        worth = near + 1.0 * (near >= LINK) + 0.5 * bulletins["free"].to_numpy()[keep] + 0.2 * np.arange(len(keep)) / len(keep)
        keep = np.sort(keep[np.argsort(-worth, kind="stable")[:BULLETINS]])
    return keep


def title_case(name):
    keep = {"GMC", "BMW", "RAM", "MKC", "MKZ", "MKX", "MKS", "MKT", "CR-V", "HR-V", "RAV4", "SRX", "CTS", "ATS", "XTS", "GTI", "EV", "FR-S", "SUV", "TDI",
            "WRX", "STI", "RDX", "MDX", "TLX", "ILX", "TSX", "TL", "RL", "NV200", "PT", "HHR", "G6", "GTO", "IS", "ES", "GS", "LS", "RX", "GX", "LX", "NX", "UX",
            "XC90", "XC60", "XC40", "V60", "S60", "S90", "XF", "XE", "XJ", "CC", "SSR", "MX-5", "GT", "SS", "DTS", "STS", "SLK", "CLK", "CLS", "CLA", "GLA",
            "GLC", "GLE", "GLK", "GLS", "ML", "GL", "LHS", "FJ", "II", "III", "IV", "LR3", "LR4", "LR2", "MPV", "RVR", "ID.4", "BRZ", "PHEV", "HD", "SD", "XL", "XLE",
            "ZDX", "NSX", "CRX", "TT", "RS", "QX", "FX", "EX", "JX", "SL", "TC", "XB", "XD", "XA", "IA", "IM", "IQ", "GR"}
    return " ".join(w if w in keep or any(c.isdigit() for c in w) else "-".join(p.capitalize() for p in w.split("-")) for w in name.split())


def quarters(dates):
    """[first quarter as year*4+q, counts...] so a timeline can be drawn from very little."""
    at = np.array([d.year * 4 + (d.month - 1) // 3 for d in dates])
    return [int(at.min()), np.bincount(at - at.min()).tolist()]


def rising(dates, today):
    """More than twice as many in the last six months as in the six before, and enough to mean something."""
    ages = np.array([(today - d).days for d in dates])
    now, before = int((ages < 183).sum()), int(((ages >= 183) & (ages < 366)).sum())
    return bool(now >= 8 and now >= 2 * max(before, 1))


def bulletins_with_flags(frame):
    """free: the maker pays for this repair, for some cars or for longer than the normal warranty.
    NHTSA's own label "Warranty Program/Extension" is not enough: it also holds dealer incentives and claim rules."""
    said = pl.col("summary").fill_null("")
    paid = said.str.contains(FREE) | said.str.head(130).str.contains(CAMPAIGN) | (pl.col("type") == "Service Campaign") | pl.col("document").str.contains(FORD)
    return frame.with_columns(free=paid.fill_null(False) & ~said.str.contains(DENY))


def car(vehicle_id, complaints, bulletins, recalls, actions, names, siblings, today):
    """complaints: this car's rows with case, vector; ordered by date."""
    v = np.stack(complaints["vector"].to_numpy()) if complaints.height else np.zeros((0, 256), np.float32)
    case = complaints["case"].to_numpy()
    order, sizes = np.unique(case, return_counts=True)
    shown = [int(c) for c, n in sorted(zip(order, sizes), key=lambda x: -x[1]) if n >= LEAST and c in names][:40]
    bv = np.stack(bulletins["vector"].to_numpy()) if bulletins.height else np.zeros((0, 256), np.float32)
    rv = np.stack(recalls["vector"].to_numpy()) if recalls.height else np.zeros((0, 256), np.float32)
    cases, centres, sample = [], [], []
    if len(bv):
        middle = [v[case == c].mean(0) / np.linalg.norm(v[case == c].mean(0)) for c in shown]
        kept = trim(bulletins, bv, middle)
        bulletins, bv = bulletins[kept], bv[kept]
    for number in shown:
        at = np.where(case == number)[0]
        rows = complaints[at]
        centre = v[at].mean(0)
        centre /= np.linalg.norm(centre)
        near = at[np.argsort(-(v[at] @ centre), kind="stable")]
        sample += near[:PER_CASE].tolist()
        groups = rows["groups"].explode().value_counts().sort(["count", "groups"], descending=[True, False])
        main = [g for g, n in groups.iter_rows() if n >= .15 * len(at) and g != "other"][:3]
        fits = lambda gs: not main or bool(set(gs) & set(main))      # noqa: E731
        b = [i for i in np.argsort(-(bv @ centre)) if (bv[i] @ centre) >= LINK][:12] if len(bv) else []
        # A recall must also be filed under a part this case is about: many mention the same words.
        r = [i for i in np.argsort(-(rv @ centre)) if (rv[i] @ centre) >= LINK_RECALL and fits(recalls["groups"][int(i)])][:4] if len(rv) else []
        miles = rows["miles"].drop_nulls()
        dates = rows["received"].to_list()
        cases.append(dict(
            id=number, name=names[number]["name"], n=len(at), all=names[number]["n"], groups=main or ["other"],
            q=quarters(dates), first=str(dates[0]), last=str(dates[-1]), rising=rising(dates, today),
            crash=int(rows["crash"].sum()), fire=int(rows["fire"].sum()), injured=int(rows["injured"].sum()), deaths=int(rows["deaths"].sum()),
            miles=np.bincount(np.minimum(miles.to_numpy() // 10000, 24), minlength=1).tolist() if len(miles) else [],
            mid=int(miles.median()) if len(miles) else None,
            b=[int(i) for i in b], r=[int(i) for i in r], also=siblings.get(number, [])))
        centres.append(centre)
    left = SAMPLE - len(sample)
    if left > 0:                                            # fill up with the newest of everything else
        rest = [i for i in range(len(case) - 1, -1, -1) if i not in set(sample)]
        sample += rest[:left]
    sample = sorted(sample)
    place = {c: i for i, c in enumerate(shown)}
    make, model, year = vehicle_id.split("|")
    return dict(
        id=vehicle_id, make=title_case(make), model=title_case(model), year=int(year), n=complaints.height,
        since=str(complaints["received"].min()), until=str(complaints["received"].max()), as_of=str(today),
        cases=cases, vc=pack(centres),
        reports=[dict(id=r["odi"], d=str(r["received"]), m=r["miles"], c=place.get(r["case"], -1), s=int(r["severe"]),
                      t=r["text"][:TEXT] + ("…" if len(r["text"]) > TEXT else "")) for r in complaints[sample].iter_rows(named=True)],
        vr=pack4(v[sample]),
        bulletins=[dict(id=b["bulletin"], doc=b["document"], d=str(b["added"]), free=b["free"], t=(b["summary"] or "")[:700]) for b in bulletins.iter_rows(named=True)],
        vb=pack4(bv),
        recalls=[dict(id=r["campaign"], d=str(r["received"]), dnd=r["do_not_drive"], park=r["park_outside"], g=r["groups"].to_list() if hasattr(r["groups"], "to_list") else list(r["groups"] or []), t=r["defect"], fix=r["remedy"]) for r in recalls.iter_rows(named=True)],
        vx=pack(rv),
        investigations=actions)


def dump(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False, default=str).encode()


__all__ = ["car", "dump", "slug", "sql", "text", "dt"]
