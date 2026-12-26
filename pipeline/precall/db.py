"""One place that opens the tables."""
import contextlib

import duckdb
import polars as pl

from .paths import DATA

NAMES = ("complaints", "complaint_vehicles", "recalls", "investigations", "bulletins", "bulletin_vehicles",
         "actions", "vehicles", "shared_parts")


@contextlib.contextmanager
def _open(memory, frames):
    with duckdb.connect() as db:
        db.execute(f"set memory_limit='{memory}'")
        db.execute("set preserve_insertion_order=false")
        for name in NAMES:
            if (path := DATA / "tables" / f"{name}.parquet").exists():
                db.execute(f"create view {name} as from '{path.as_posix()}'")
        for name, frame in frames.items():
            db.register(name, frame)
        yield db


def sql(query, memory="3GB", **frames):
    with _open(memory, frames) as db:
        return pl.from_arrow(db.sql(query).to_arrow_table())


def copy(query, folder, by, memory="3GB", **frames):
    """Write a query to parquet files, one folder per value of a column, without holding it all in memory."""
    with _open(memory, frames) as db:
        db.execute("set threads=4")
        db.execute(f"copy ({query}) to '{folder.as_posix()}' (format parquet, partition_by ({by}), compression zstd)")
