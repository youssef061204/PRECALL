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

SAMPLE, PER_CASE, TEXT = 320, 40, 700
LEAST = 4                          # complaints a case needs, on this car, to be shown
LINK = 0.42                        # case-to-bulletin similarity needed to show them together
LINK_RECALL = 0.42
FREE = (r"(?i)customer satisfaction program|extended (?:warranty|coverage)|(?:warranty|coverage) (?:extension|is extended|has been extended)|"
        r"extend(?:s|ing|ed)? (?:the |its )?(?:[a-z-]+ ){0,4}(?:warranty|coverage)|special coverage|free of charge|no (?:charge|cost) to|"
        r"customer support program|service campaign")
FORD = r"^\d\d[BMN]\d\d"          # Ford's own numbers for programs that pay for a repair without a recall


def slug(vehicle_id):
    make, model, year = vehicle_id.split("|")
    return re.sub(r"[^a-z0-9]+", "-", f"{year} {make} {model}".lower()).strip("-")


def pack(vectors):
    """Unit rows as 8-bit integers, base64."""
    return base64.b64encode(np.clip(np.round(np.asarray(vectors, np.float32) * 254), -127, 127).astype(np.int8).tobytes()).decode()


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
    paid = pl.col("type").is_in(["Warranty Program/Extension"]) | pl.col("summary").str.contains(FREE) | pl.col("document").str.contains(FORD)
    return frame.with_columns(free=paid.fill_null(False))


def car(vehicle_id, complaints, bulletins, recalls, actions, names, siblings, today):
    """complaints: this car's rows with case, vector; ordered by date."""
    v = np.stack(complaints["vector"].to_numpy()) if complaints.height else np.zeros((0, 256), np.float32)
    case = complaints["case"].to_numpy()
    order, sizes = np.unique(case, return_counts=True)
    shown = [int(c) for c, n in sorted(zip(order, sizes), key=lambda x: -x[1]) if n >= LEAST and c in names][:40]
    bv = np.stack(bulletins["vector"].to_numpy()) if bulletins.height else np.zeros((0, 256), np.float32)
    rv = np.stack(recalls["vector"].to_numpy()) if recalls.height else np.zeros((0, 256), np.float32)
    cases, centres, sample = [], [], []
    for number in shown:
        at = np.where(case == number)[0]
        rows = complaints[at]
        centre = v[at].mean(0)
        centre /= np.linalg.norm(centre)
        near = at[np.argsort(-(v[at] @ centre), kind="stable")]
        sample += near[:PER_CASE].tolist()
        groups = rows["groups"].explode().value_counts(sort=True)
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
        vr=pack(v[sample]),
        bulletins=[dict(id=b["bulletin"], doc=b["document"], d=str(b["added"]), free=b["free"], t=(b["summary"] or "")[:900]) for b in bulletins.iter_rows(named=True)],
        vb=pack(bv),
        recalls=[dict(id=r["campaign"], d=str(r["received"]), dnd=r["do_not_drive"], park=r["park_outside"], t=r["defect"], fix=r["remedy"]) for r in recalls.iter_rows(named=True)],
        vx=pack(rv),
        investigations=actions)


def dump(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False, default=str).encode()


__all__ = ["car", "dump", "slug", "sql", "text", "dt"]
