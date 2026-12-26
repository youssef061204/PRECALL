"""Remember the day each complaint first appeared.

NHTSA's "date added" equals "date received" in almost every row, so the files hide how
long a complaint waits before it is published. Comparing one day's file with the next
measures it. Complaints already present on the first run have no known delay.
"""
import datetime as dt
import os

import polars as pl

from .paths import CLEAN, STATE

SEEN = STATE / "first_seen.parquet"


def update(today=None):
    today = today or dt.date.today()
    now = (pl.scan_parquet(CLEAN / "complaints/*.parquet").group_by("odi").agg(pl.col("received").min())
           .with_columns(pl.col("odi").cast(pl.Int64)).collect())
    if SEEN.exists():
        seen = pl.read_parquet(SEEN)
        new = now.join(seen, on="odi", how="anti").with_columns(first_seen=pl.lit(today))
        seen = pl.concat([seen, new.select(seen.columns)])
    else:
        new = now.clear()
        seen = now.with_columns(first_seen=pl.lit(None, pl.Date))
    SEEN.parent.mkdir(parents=True, exist_ok=True)
    part = SEEN.with_name(SEEN.name + ".part")
    seen.sort("odi").write_parquet(part, compression="zstd")
    os.replace(part, SEEN)
    delay = seen.drop_nulls("first_seen").select((pl.col("first_seen") - pl.col("received")).dt.total_days())
    days = delay.to_series()
    return dict(known=seen.height, new=new.height, measured=len(days),
                median_delay_days=days.median(), p90_delay_days=days.quantile(0.9))
