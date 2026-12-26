"""Does the grouping put the same faults together? B-cubed F1 on 180 hand-labelled complaints from three cars.

The join and merge levels are chosen on the Escape and the Grand Cherokee. The CR-V is held out.
'?' marks complaints whose fault cannot be told from the text; they are grouped but not scored."""
import concurrent.futures as cf
import json
import os

import numpy as np
from common import DATA, EVIDENCE, GOLD, pl, sql

from precall import cases
from precall.faults import VECTORS, centred, complaints

gold = pl.read_parquet(GOLD / "cases.parquet").with_columns(truth=pl.Series([w for s in json.loads((GOLD / "cases.json").read_text()) for w in s.split()]))
pairs = complaints()
mean, store = np.load(VECTORS / "mean.npy"), np.load(VECTORS / "complaints.npy", mmap_mode="r")
sets = {}
for car, g in gold.group_by("vehicle_id", maintain_order=True):
    line = car[0].rsplit("|", 1)[0]
    rows = pairs.filter(pl.col("line") == line).select("odi", "row").unique().sort("row")
    at = {o: i for i, o in enumerate(rows["odi"])}
    keep = g.filter((pl.col("truth") != "?") & pl.col("odi").is_in(rows["odi"].implode()))
    sets[car[0]] = (centred(store[rows["row"].to_numpy()], mean), np.array([at[o] for o in keep["odi"]]), keep["truth"].to_numpy(), rows["odi"])


def bcubed(got, truth):
    p = np.mean([(truth[got == g] == t).mean() for g, t in zip(got, truth)])
    r = np.mean([(got[truth == t] == g).mean() for g, t in zip(got, truth)])
    return 100 * np.array([2 * p * r / (p + r), p, r])


def score(car, join, merge):
    v, at, truth, _ = sets[car]
    return bcubed(cases.group(v, join, merge)[at], truth)


names = list(sets)
tune = [names[0], names[2]]
steps = [(j, m) for j in (.3, .35, .4, .45, .5) for m in (.6, .65, .7, .75, .8)]
with cf.ThreadPoolExecutor(os.cpu_count() // 2) as pool:
    got = list(pool.map(lambda a: score(*a)[0], [(c, j, m) for j, m in steps for c in tune]))
grid = {s: (got[2 * i] + got[2 * i + 1]) / 2 for i, s in enumerate(steps)}
join, merge = max(grid, key=grid.get)
code = {}
for car in names:
    odi = pl.DataFrame(dict(odi=sets[car][3])).join(sql("select odi, array_to_string(groups, '+') as g from complaints"), on="odi", how="left", maintain_order="left")["g"].fill_null("")
    code[car] = bcubed(odi.to_numpy()[sets[car][1]], sets[car][2])
# Stability: how many complaints keep their case when the last year of data arrives.
kept = []
for car in names:
    v = sets[car][0]
    n = int(len(v) * .9)
    kept.append(float((cases.group(v[:n], join, merge) == cases.group(v, join, merge)[:n]).mean()))
report = dict(command="uv run --group train python train/cases_eval.py", labelled=gold.height, scored=int(sum(len(s[1]) for s in sets.values())), join=join, merge=merge,
              chosen_on=tune, held_out=names[1],
              cars={c: dict(zip(("f1", "precision", "recall"), score(c, join, merge).round(1).tolist())) | dict(nhtsa_component_f1=round(float(code[c][0]), 1)) for c in names},
              keep_case_after_10_percent_more_data=[round(100 * k, 1) for k in kept])
(EVIDENCE / "cases.json").write_bytes((json.dumps(report, indent=1) + "\n").encode())
print({k: round(float(v), 1) for k, v in grid.items()})
print(json.dumps(report, indent=1))
