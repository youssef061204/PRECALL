"""The public record: every weekly forecast is hashed and chained, so none can be changed, removed or slipped in later."""
import datetime as dt
import hashlib
import json

import polars as pl

from . import forecast, graph
from .paths import ROOT

LOG = ROOT / "record"
SIZE = 50


def dump(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False, default=str) + "\n").encode()


def digest(raw):
    return hashlib.sha256(raw.rstrip(b"\n")).hexdigest()


def lines(log=LOG):
    path = log / "ledger.jsonl"
    return path.read_bytes().splitlines() if path.exists() else []


def append(kind, name, value, log=LOG):
    path = log / name
    if path.exists():
        raise FileExistsError(f"{name} is already published and cannot be replaced")
    raw, before = dump(value), lines(log)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    entry = dict(seq=len(before), kind=kind, file=name, sha256=digest(raw), prev=digest(before[-1]) if before else "0" * 64)
    with (log / "ledger.jsonl").open("ab") as out:
        out.write(dump(entry))


def verify(log=LOG):
    """Raise if any published file was changed, removed, added or reordered. Returns how many there are."""
    previous, listed = "0" * 64, set()
    for seq, line in enumerate(lines(log)):
        entry = json.loads(line)
        if entry["seq"] != seq or entry["prev"] != previous:
            raise ValueError(f"The ledger is broken at line {seq}")
        path = log / entry["file"]
        if not path.exists() or digest(path.read_bytes()) != entry["sha256"]:
            raise ValueError(f"{entry['file']} differs from its published hash")
        listed.add(entry["file"])
        previous = digest(line)
    found = {p.relative_to(log).as_posix() for kind in ("forecasts", "scores") for p in (log / kind).glob("*.json")}
    if found != listed:
        raise ValueError(f"Files missing from the ledger: {sorted(found - listed)}")
    return len(listed)


def issue(day, log=LOG, db=None):
    """Freeze this week's lists: ours, the rival rules and a random one, all cut the same way."""
    name = f"forecasts/{day}.json"
    if (log / name).exists():
        return None
    db = db or forecast.connect()
    frame = forecast.features(db, day, graph.build(before=day)).filter(~pl.col("active"))
    frame = frame.with_columns(line=pl.col("vehicle_id").str.replace(r"\|\d+$", ""))
    lists = {}
    for rule, score in forecast.rules(frame, seed=int(day.strftime("%Y%m%d"))).items():
        best = forecast.pick(frame.with_columns(s=pl.Series(score)), SIZE)
        lists[rule] = [dict(rank=i + 1, vehicle=r["vehicle_id"], part=r["g"], reports_12_months=r["n12"], reports_year_before=r["n24"], actions_nearby=r["line_gov12"])
                       for i, r in enumerate(best.iter_rows(named=True))]
    newest = db.sql(f"select max(received) from c where received <= '{day}'").fetchall()[0][0]
    append("forecast", name, dict(day=day, ends=day + dt.timedelta(days=forecast.HORIZON), newest_complaint=newest, units=frame.height, ours=forecast.RULE,
                                  target="a new NHTSA investigation, or a recall NHTSA influenced, on this model year and part within 365 days", lists=lists), log)
    return name


def hits(value, db):
    """Which listed faults have seen action so far. {rule: {rank: [action, date]}}"""
    acted = {(r["vehicle_id"], r["g"]): [r["action"], str(r["acted"])] for r in forecast.outcomes(db, dt.date.fromisoformat(value["day"])).iter_rows(named=True)}
    return {rule: {r["rank"]: acted[r["vehicle"], r["part"]] for r in rows if (r["vehicle"], r["part"]) in acted} for rule, rows in value["lists"].items()}


def settle(today, log=LOG, db=None):
    """Score every forecast whose year is over. The extra 30 days let late-published actions arrive."""
    db, done = db or forecast.connect(), []
    for path in sorted((log / "forecasts").glob("*.json")):
        value, name = json.loads(path.read_bytes()), f"scores/{path.name}"
        if (log / name).exists() or dt.date.fromisoformat(value["ends"]) + dt.timedelta(days=30) > today:
            continue
        found = hits(value, db)
        append("score", name, dict(forecast=f"forecasts/{path.name}", settled=today, hits=found, precision={k: round(len(v) / len(value["lists"][k]), 4) for k, v in found.items()}), log)
        done.append(name)
    return done


__all__ = ["append", "hits", "issue", "settle", "verify"]
