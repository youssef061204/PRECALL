import sys
from pathlib import Path

import duckdb
import polars as pl

from precall import text
from precall.paths import DATA, EVIDENCE, ROOT

sys.stdout.reconfigure(encoding="utf-8")
WORK = DATA / "train"
WORK.mkdir(parents=True, exist_ok=True)
GOLD = ROOT / "train" / "gold"
TEACHER = "Qwen/Qwen3-Embedding-0.6B"


def sql(query):
    with duckdb.connect() as db:
        db.execute("set memory_limit='3GB'")
        db.execute("set preserve_insertion_order=false")
        for name in ("complaints", "complaint_vehicles", "recalls", "investigations", "bulletins",
                     "bulletin_vehicles", "actions", "vehicles"):
            db.execute(f"create view {name} as from '{(DATA / 'tables' / name).as_posix()}.parquet'")
        return pl.from_arrow(db.execute(query).to_arrow_table())
