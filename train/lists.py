"""Training lists: a short question and 24 texts about the same car, scored by the teacher.

The question is one or two sentences cut from a real complaint. The texts are other complaints,
bulletins and recalls for the same car, which makes nearly all of them hard negatives. Gold-set
cars and everything received from 2025 on are left out. `--before 2012-01-01` builds the
time-safe version for the forecast backtest."""
import argparse
import re

import numpy as np
from common import GOLD, WORK, pl, sql, text
from gold_pool import TASK, load_teacher, teach

DOCS, QUESTIONS = 24, 4


def cut(value, rng):
    parts = [p.strip() for p in re.split(r"(?<=[.!?;])\s+", value) if len(p.strip()) > 20]
    if not parts:
        return value[:160]
    i = rng.integers(len(parts))
    return " ".join(parts[i:i + rng.integers(1, 3)])[:240]


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--before", default="2025-01-01")
    args.add_argument("--groups", type=int, default=6000)
    args.add_argument("--name", default="lists")
    args = args.parse_args()
    gold = pl.read_parquet(GOLD / "sources.parquet")["vehicle_id"].to_list()
    skip = ",".join("'" + g.replace("'", "''") + "'" for g in gold)
    before = f"received < '{args.before}'"
    picked = sql(f"""
      with n as (select vehicle_id, count(*) as n from complaint_vehicles join complaints using (odi)
                 where {before} and vehicle_id not in ({skip}) group by 1 having count(*) >= 24),
      copies as (select vehicle_id, unnest(range(least(12, 1 + n // 60))) as copy from n)
      select vehicle_id, copy, row_number() over () as g from (select * from copies order by hash(vehicle_id || copy) limit {args.groups})""")
    import duckdb
    from precall.paths import DATA
    tables = (DATA / "tables").as_posix()
    with duckdb.connect() as db:
        db.execute("set memory_limit='3GB'")
        db.execute("set preserve_insertion_order=false")
        db.register("picked", picked)
        # Choose ids first and fetch their text afterwards: sorting the text itself runs out of memory.
        c = pl.from_arrow(db.execute(f"""
          with k as (select g, odi from (select g, odi, row_number() over (partition by g order by hash(odi || g)) as k
            from picked join '{tables}/complaint_vehicles.parquet' using (vehicle_id)
            join (select odi from '{tables}/complaints.parquet' where {before} and length(text) > 40) using (odi)) where k <= {DOCS + QUESTIONS})
          select g, text from k join '{tables}/complaints.parquet' using (odi)""").to_arrow_table())
        b = pl.from_arrow(db.execute(f"""
          with k as (select g, bulletin from (select g, bulletin, row_number() over (partition by g order by hash(bulletin || g)) as k
            from picked join '{tables}/bulletin_vehicles.parquet' using (vehicle_id)
            join (select bulletin from '{tables}/bulletins.parquet' where added < '{args.before}' and length(summary) > 40) using (bulletin)) where k <= 6)
          select g, summary from k join '{tables}/bulletins.parquet' using (bulletin)""").to_arrow_table())
    c, b = c.with_columns(text.fault("text")), b.with_columns(text.bulletin("summary"))
    complaints = {k[0]: v["fault"].to_list() for k, v in c.group_by("g")}
    bulletins = {k[0]: v["fault"].to_list() for k, v in b.group_by("g")}
    rng, rows = np.random.default_rng(1), []
    for g, own in sorted(complaints.items()):
        if len(own) < 16:
            continue
        ask, rest = own[:QUESTIONS], own[QUESTIONS:]
        extra = bulletins.get(g, [])
        # Two questions keep their own complaint in the list, so an exact answer exists.
        docs = (ask[:2] + extra + rest)[:DOCS]
        rows.append(dict(g=g, questions=[cut(a, rng) for a in ask], docs=docs))
    frame = pl.DataFrame(rows)
    print("groups", frame.height, flush=True)
    questions, docs = frame["questions"].explode().to_list(), frame["docs"].explode()
    unique = docs.unique(maintain_order=True)
    print("texts", len(unique), "questions", len(questions), flush=True)
    teacher, tokenizer = load_teacher()
    q = teach([TASK + t for t in questions], teacher, tokenizer)
    # Work in slices so progress is visible and an interruption loses little.
    parts = []
    for start in range(0, len(unique), 8192):
        parts.append(teach(unique[start:start + 8192].to_list(), teacher, tokenizer).astype(np.float16))
        print(f"{start + 8192:,}/{len(unique):,}", flush=True)
    d = np.concatenate(parts)
    where = {t: i for i, t in enumerate(unique)}
    scores = [(q[i * QUESTIONS:(i + 1) * QUESTIONS] @ d[[where[t] for t in row]].astype(np.float32).T).ravel().tolist()
              for i, row in enumerate(frame["docs"].to_list())]
    frame.with_columns(scores=pl.Series(scores, dtype=pl.List(pl.Float32))).write_parquet(WORK / f"{args.name}.parquet")


if __name__ == "__main__":
    main()
