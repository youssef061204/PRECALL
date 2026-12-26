"""Choose forecast settings by walk-forward over 2013-2022. Never reads 2023 onwards."""
import json
import sys

import numpy as np
from backtest import SETTINGS, columns, table
from common import WORK, pl

from precall.forecast import pick
import lightgbm as lgb

data = pl.read_parquet(WORK / "units.parquet").filter(~pl.col("active") & (pl.col("day") < pl.date(2023, 1, 1)))
data = data.with_columns(line=pl.col("vehicle_id").str.replace(r"\|\d+$", ""), year=pl.col("day").dt.year())
share = data.filter("hit").group_by("day", "action").agg(size=pl.len())
data = data.join(share, on=["day", "action"], how="left", maintain_order="left")
names = [c for c in columns(data) if c not in ("line", "year", "size")]
y, year, day = data["hit"].to_numpy(), data["year"].to_numpy(), data["day"].to_numpy()
size = data["size"].fill_null(1).to_numpy()
rng = np.random.default_rng(0)
keep_row = y | (rng.random(len(y)) < .35)
X = table(data, names)
within = {}
for c in ("n3", "n6", "n12", "growth", "surge", "severe", "near12"):          # rank among that day's units
    within[c] = (data.select(pl.col(c).rank("average").over("day") / pl.len().over("day")).to_series().to_numpy())


def run(cols, power, extra=(), settings={}, rounds=150, target=None):
    use = [names.index(c) for c in cols]
    x = np.column_stack([X[:, use]] + [within[c] for c in extra] + [X[:, -1]])
    s = np.full(len(y), np.nan)
    for test in range(2013, 2023):
        past = keep_row & (day + np.timedelta64(365, "D") < np.datetime64(f"{test}-01-01"))
        w = np.where(y, size.astype(float) ** -power, 1 / .35)
        m = lgb.train(SETTINGS | dict(learning_rate=.05, num_threads=8) | settings, lgb.Dataset(x[past], y[past], weight=w[past], categorical_feature=[x.shape[1] - 1]), rounds)
        s[year == test] = m.predict(x[year == test])
    return s


def show(name, s):
    f = pick(data.with_columns(s=pl.Series(s)).filter(pl.col("year") >= 2013))
    by = f.group_by("year").agg(pl.col("hit").mean()).sort("year")["hit"].to_numpy()
    print(f"{name:34s} P@50 {100*f['hit'].mean():5.1f}  worst year {100*by.min():4.1f}  actions {f.filter('hit')['action'].n_unique():3d}  by year {(100*by).round().astype(int).tolist()}", flush=True)
    return s


r = lambda s: data.select(pl.Series(s).rank().over(data["day"]) / pl.len().over("day")).to_series().to_numpy() if False else pl.DataFrame(dict(d=data["day"], s=s)).select(pl.col("s").rank().over("d") / pl.len().over("d")).to_series().to_numpy()      # noqa: E731
for c in ("n12", "growth", "surge", "severe"):
    show(c, data[c].to_numpy().astype(float))
show("line_gov12", data["line_gov12"].to_numpy() + data["n12"].to_numpy() / 1e5)
n12, g = data["n12"].to_numpy(), data["growth"].to_numpy()
show("excess (n12-n24)/sqrt", (n12 - data["n24"].to_numpy()) / np.sqrt(n12 + data["n24"].to_numpy() + 1))
nohist = [c for c in names if "gov" not in c and "own" not in c and c not in ("w_parts",)]
a = show("all, unweighted", run(names, 0))
b = show("all, weight 1/n", run(names, 1))
c = show("all, weight 1/sqrt n", run(names, .5))
d = show("no history, 1/n", run(nohist, 1))
e = show("all + ranks, 1/n", run(names, 1, within))
f = show("no history + ranks, 1/n", run(nohist, 1, within))
h = show("all+ranks 1/n, 7 leaves", run(names, 1, within, dict(num_leaves=7, min_data_in_leaf=400)))
show("blend h + growth rank", r(h) + r(g) * .5)
show("blend f + b", r(f) + r(b))
