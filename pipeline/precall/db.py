"""One place that opens the tables."""
import duckdb
import polars as pl

from .paths import DATA

NAMES = ("complaints", "complaint_vehicles", "recalls", "investigations", "bulletins", "bulletin_vehicles",
         "actions", "vehicles", "shared_parts")


def sql(query, memory="3GB", **frames):
    with duckdb.connect() as db:
        db.execute(f"set memory_limit='{memory}'")
        db.execute("set preserve_insertion_order=false")
        for name in NAMES:
            if (path := DATA / "tables" / f"{name}.parquet").exists():
                db.execute(f"create view {name} as from '{path.as_posix()}'")
        for name, frame in frames.items():
            db.register(name, frame)
        return pl.from_arrow(db.sql(query).to_arrow_table())
