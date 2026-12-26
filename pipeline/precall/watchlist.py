"""What the Watchlist and Record pages show, read from the public record and never recomputed."""
import datetime as dt
import gzip
import json

import polars as pl

from . import forecast, ledger
from .db import sql
from .faults import SITE
from .publish import dump, slug, title_case


def _case(path, part, today):
    """The fault behind a listed part: the car's case for that part with the most reports in the past year."""
    if not path.exists():
        return None
    data, now = json.loads(gzip.decompress(path.read_bytes())), today.year * 4 + (today.month - 1) // 3
    best = None
    for c in data["cases"]:
        if part in c["groups"]:
            start, counts = c["q"]
            recent = sum(n for i, n in enumerate(counts) if start + i > now - 4)
            if recent and (best is None or recent > best[0]):
                best = recent, dict(case=c["id"], name=c["name"], q=c["q"], n=c["n"])
    return best and best[1]


def write():
    newest = max((ledger.LOG / "forecasts").glob("*.json"))
    value, today = json.loads(newest.read_bytes()), dt.date.fromisoformat(newest.stem)
    acts = sql(f"""select action, min(date) as date, split_part(vehicle_id, '|', 1) || '|' || split_part(vehicle_id, '|', 2) as line, component_group as part, min(kind) as kind,
                   list(distinct split_part(vehicle_id, '|', 3)::int order by split_part(vehicle_id, '|', 3)::int) as years
                   from actions where government and date <= '{today}' and date > date '{today}' - 365 group by all""")
    items = []
    for r in value["lists"][value["ours"]]:
        make, model, year = r["vehicle"].split("|")
        name = slug(r["vehicle"])
        near = acts.filter((pl.col("line") == f"{make}|{model}") & (pl.col("part") == r["part"])).sort(["date", "action"], descending=True)
        found = _case(SITE / "car" / f"{name}.gz", r["part"], today)
        items.append(dict(rank=r["rank"], car=f"{year} {title_case(make)} {title_case(model)}", make=title_case(make), part=r["part"], recent=r["reports_12_months"], before=r["reports_year_before"],
                          slug=name if (SITE / "car" / f"{name}.gz").exists() else None, **(found or {}),
                          why=[dict(id=a["action"], kind=a["kind"], date=str(a["date"]), years=a["years"]) for a in near.iter_rows(named=True)][:3]))
    (SITE / "watchlist.json").write_bytes(dump(dict(day=value["day"], ends=value["ends"], newest=value["newest_complaint"], units=value["units"], items=items)))
    db, live = forecast.connect(), []
    for path in sorted((ledger.LOG / "forecasts").glob("*.json")):
        old = json.loads(path.read_bytes())
        found = ledger.hits(old, db)
        live.append(dict(day=old["day"], ends=old["ends"], size=len(old["lists"][old["ours"]]), so_far={k: len(v) for k, v in found.items()}))
    book = [json.loads(line) for line in ledger.lines()]
    (SITE / "record.json").write_bytes(dump(dict(files=ledger.verify(), book=book, live=live)))
    print(f"watchlist: {sum('case' in i for i in items)} of {len(items)} linked to a fault")
