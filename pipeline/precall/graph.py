"""Find cars that share parts, from nothing but which bulletins cover which cars.

A bulletin about one engine or door latch names every car that uses it, so two cars covered by
the same narrow bulletins share hardware. Bulletins naming many cars count for little."""
import datetime as dt

import numpy as np
import polars as pl
from scipy import sparse

from .db import sql
from .paths import DATA

SHARED = 0.25      # similarity above which two cars are treated as sharing parts


def matrix(before=None):
    """Rows are vehicles, columns bulletins, weighted by how few cars each bulletin names."""
    limit = f"where added < '{before}'" if before else ""
    rows = sql(f"""
      with e as (select vehicle_id, bulletin from bulletin_vehicles
                 join (select bulletin from bulletins {limit}) using (bulletin)
                 where split_part(vehicle_id, '|', 3)::int between 1995 and 2030),
      n as (select bulletin, count(*) as n from e group by 1 having count(*) between 2 and 150)
      select vehicle_id, bulletin, n from e join n using (bulletin) order by vehicle_id, bulletin""")
    vehicles = rows["vehicle_id"].unique().sort()
    r = rows["vehicle_id"].cast(pl.Enum(vehicles)).to_physical().to_numpy()
    c = rows["bulletin"].rank("dense").to_numpy().astype(np.int64) - 1
    m = sparse.csr_matrix(((np.log(200 / rows["n"].to_numpy())).astype(np.float32), (r, c)))
    size = np.asarray(m.multiply(m).sum(1)).ravel()
    keep = np.diff(m.indptr) >= 5                    # too few bulletins to compare
    return vehicles, sparse.diags((keep / np.sqrt(np.maximum(size, 1e-9))).astype(np.float32)) @ m


def build(before=None):
    vehicles, m = matrix(before)
    years = np.array([int(v.rsplit("|", 1)[1]) for v in vehicles])
    lines = np.array([v.rsplit("|", 1)[0] for v in vehicles])
    parts = []
    for year in np.unique(years):                    # only compare cars of the same year
        at = np.where(years == year)[0]
        s = sparse.triu(m[at] @ m[at].T, 1).tocoo()
        good = s.data >= SHARED
        parts.append(pl.DataFrame(dict(year=np.full(good.sum(), year), a=lines[at[s.row[good]]], b=lines[at[s.col[good]]],
                                       similarity=s.data[good].astype(np.float64).round(4))))
    return pl.concat(parts).sort("year", "a", "b")


def similarity(edges, a, b, year):
    row = edges.filter((pl.col("year") == year) & (((pl.col("a") == a) & (pl.col("b") == b)) | ((pl.col("a") == b) & (pl.col("b") == a))))
    return row["similarity"][0] if row.height else 0.0


def write(before: dt.date | None = None):
    edges = build(before)
    edges.write_parquet(DATA / "tables" / "shared_parts.parquet", compression="zstd")
    return edges
