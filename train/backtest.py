"""Walk-forward backtest. To forecast in year Y the model sees only forecasts whose year had ended before Y began.

Settings were chosen on 2020-2022. 2023-2025 confirms them. Every list has 50 faults, at most one per
model and part group, and every method is cut the same way."""
import argparse
import json

import lightgbm as lgb
import numpy as np
from common import EVIDENCE, WORK, pl

from precall.forecast import columns

SETTINGS = dict(objective="binary", learning_rate=0.03, num_leaves=15, min_data_in_leaf=200, feature_fraction=0.5, bagging_fraction=0.7, bagging_freq=1,
                lambda_l2=20.0, verbosity=-1, num_threads=6, seed=0, deterministic=True, force_row_wise=True)
ROUNDS, SEEDS = 350, 5
SPANS = {"tune 2020-2022": (2020, 2022), "confirm 2023-2025": (2023, 2025)}


def table(frame, names):
    groups = sorted(frame["g"].unique())
    return np.column_stack([frame[c].cast(pl.Float64).to_numpy() for c in names] + [frame["g"].cast(pl.Enum(groups)).to_physical().to_numpy()])


def fit(x, y, weight=None, settings=SETTINGS, rounds=ROUNDS, seeds=SEEDS):
    return [lgb.train(settings | dict(seed=s), lgb.Dataset(x, y, weight=weight, categorical_feature=[x.shape[1] - 1]), rounds) for s in range(seeds)]


def predict(models, x):
    return np.mean([m.predict(x) for m in models], axis=0)


def pick(frame, k=50):
    """The k highest per forecast, one per model and part group."""
    return (frame.sort(["day", "s", "vehicle_id", "g"], descending=[False, True, False, False])
            .unique(["day", "line", "g"], keep="first", maintain_order=True).group_by("day", maintain_order=True).head(k))


def interval(a, b=None, draws=4000):
    """95% interval for precision (or the gap to b). Resamples whole actions, since one can cover many cars,
    and whole model-and-part faults among the misses, since the same one is listed quarter after quarter."""
    rng = np.random.default_rng(0)
    both = [a] if b is None else [a, b]
    keys = pl.concat([f.select(k=pl.coalesce("action", pl.col("line") + pl.col("g"))) for f in both])["k"].unique().sort()
    out = []
    parts = []
    for f in both:
        at = f.select(k=pl.coalesce("action", pl.col("line") + pl.col("g")))["k"].cast(pl.Enum(keys)).to_physical().to_numpy()
        parts.append((np.bincount(at, f["hit"].to_numpy(), len(keys)), np.bincount(at, minlength=len(keys))))
    for _ in range(draws):
        w = rng.poisson(1.0, len(keys))
        p = [(w @ h) / max(1, w @ n) for h, n in parts]
        out.append(p[0] - (p[1] if b is not None else 0))
    return [round(100 * float(x), 1) for x in np.percentile(out, [2.5, 97.5])]


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--units", default="units")
    args.add_argument("--text", action="store_true")
    args = args.parse_args()
    data = pl.read_parquet(WORK / f"{args.units}.parquet").filter(~pl.col("active"))
    if args.text:
        data = data.join(pl.read_parquet(WORK / "unit_text.parquet"), on=["vehicle_id", "g", "day"], how="left")
    data = data.with_columns(line=pl.col("vehicle_id").str.replace(r"\|\d+$", ""), year=pl.col("day").dt.year())
    names = [c for c in columns(data) if c not in ("line", "year")]
    x, y, year = table(data, names), data["hit"].to_numpy(), data["year"].to_numpy()
    scored, gain = np.full(len(y), np.nan), 0
    ends = data["day"].to_numpy() + np.timedelta64(365, "D")
    for test in range(2020, 2026):
        past = ends < np.datetime64(f"{test}-01-01")
        models = fit(x[past], y[past])
        scored[year == test] = predict(models, x[year == test])
        gain = gain + np.mean([m.feature_importance("gain") for m in models], axis=0)
    rng = np.random.default_rng(11)
    methods = dict(model=scored, raw_count=data["n12"].to_numpy().astype(float), growth=data["growth"].to_numpy(), surge=data["surge"].to_numpy(),
                   severe=data["severe"].to_numpy().astype(float), prior_action=data["line_gov12"].to_numpy() + data["n12"].to_numpy() / 1e5, random=rng.random(len(y)))
    report = dict(command="uv run --group train python train/backtest.py", unit="model year x part group, 3+ distinct complaints in the past year, no government action in the past year",
                  target="new NHTSA investigation or NHTSA-influenced recall within 365 days", spans={})
    for span, (a, b) in SPANS.items():
        keep = (year >= a) & (year <= b)
        lists = {m: pick(data.with_columns(s=pl.Series(s)).filter(pl.Series(keep))) for m, s in methods.items()}
        base = float(y[keep].mean())
        rows = {m: dict(precision50=round(100 * f["hit"].mean(), 1), interval95=interval(f), actions=f.filter("hit")["action"].n_unique()) for m, f in lists.items()}
        simple = max((m for m in lists if m not in ("model", "random")), key=lambda m: rows[m]["precision50"])
        report["spans"][span] = dict(forecasts=int(data.filter(pl.Series(keep))["day"].n_unique()), units=int(keep.sum()), base_rate=round(100 * base, 2), methods=rows, best_simple=simple,
                                     gain_over_best_simple=dict(points=round(rows["model"]["precision50"] - rows[simple]["precision50"], 1), interval95=interval(lists["model"], lists[simple])))
        p = scored[keep]
        bins = np.array_split(np.argsort(p), 10)
        report["spans"][span]["calibration"] = [dict(said=round(100 * float(p[i].mean()), 2), happened=round(100 * float(y[keep][i].mean()), 2)) for i in bins]
    order = np.argsort(-gain)
    report["top_features"] = [(names + ["part group"])[i] for i in order[:12]]
    if not args.text:
        (EVIDENCE / "backtest.json").write_bytes((json.dumps(report, indent=1) + "\n").encode())
    data.select("vehicle_id", "g", "day").with_columns(s=pl.Series(scored)).write_parquet(WORK / "scores.parquet")
    for span, r in report["spans"].items():
        print(span, r["base_rate"], {m: (v["precision50"], v["interval95"], v["actions"]) for m, v in r["methods"].items()}, r["best_simple"], r["gain_over_best_simple"])
        print("  ", r["calibration"][-4:])
    print(report["top_features"])


if __name__ == "__main__":
    main()
