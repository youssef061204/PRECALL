"""Score every system on ordering the same 20 texts per question (gold set, nDCG@10)."""
import argparse
import json

import numpy as np
from common import EVIDENCE, GOLD, pl, sql, text
from embed import load
from gold_pool import TASK, bm25, documents, load_teacher, teach

GRADES = json.loads((GOLD / "labels_a.json").read_text())


def ndcg(order, grades, k=10):
    gain = lambda g: (2.0 ** np.asarray(g, float) - 1) / np.log2(np.arange(len(g)) + 2)      # noqa: E731
    return gain(np.asarray(grades)[order[:k]]).sum() / gain(np.sort(grades)[::-1][:k]).sum()


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--weights", nargs="*", default=["encoder"])
    args.add_argument("--skip-teacher", action="store_true")
    args = args.parse_args()
    pairs = pl.read_parquet(GOLD / "pairs.parquet")
    questions = [(q[0], g["query"][0], g["fault"].to_list(), [int(x) for x in GRADES[q[0]]], g["vehicle_id"][0])
                 for q, g in pairs.group_by("q", maintain_order=True)]
    questions = [q for q in questions if max(q[3]) > 0]
    systems = {}
    # Keyword search takes its word statistics from the whole car, as it would in use.
    keyword = []
    for _, query, docs, _, vehicle in questions:
        everything = documents(vehicle)["fault"].to_list()
        extra = [d for d in docs if d not in set(everything)]
        s = dict(zip(everything + extra, bm25(query, everything + extra)))
        keyword.append(np.array([s[d] for d in docs]))
    systems["bm25"] = keyword
    rng = np.random.default_rng(0)
    systems["random"] = [rng.random(len(q[2])) for q in questions]
    background = sql("select text from complaints where received < '2025-01-01' order by hash(odi || 'mean') limit 20000").with_columns(text.fault("text"))["fault"].to_list()
    for name in [None, *args.weights]:
        encoder = load(name)
        centre = encoder.encode(background, dim=256, length=128).mean(0)
        for dim in (768, 256):
            systems[f"{name or 'untouched'}-{dim}"] = [encoder.encode(d, dim=dim) @ encoder.encode([q], dim=dim, query=True)[0] for _, q, d, _, _ in questions]
        shift = lambda v: (v - centre) / np.linalg.norm(v - centre, axis=1, keepdims=True)      # noqa: E731
        systems[f"{name or 'untouched'}-256-centred"] = [shift(encoder.encode(d, dim=256)) @ shift(encoder.encode([q], dim=256, query=True))[0] for _, q, d, _, _ in questions]
    if not args.skip_teacher:
        teacher, tokenizer = load_teacher()
        systems["teacher"] = [teach(d, teacher, tokenizer) @ teach([TASK + q], teacher, tokenizer)[0] for _, q, d, _, _ in questions]
    each = {name: np.array([ndcg(np.argsort(-s, kind="stable"), q[3]) for s, q in zip(scores, questions)]) for name, scores in systems.items()}
    report = dict(command="uv run --group train python train/evaluate.py", questions=len(questions), pairs=20 * len(questions), metric="nDCG@10 x 100",
                  systems={k: round(100 * v.mean(), 1) for k, v in each.items()})
    mine = each[f"{args.weights[-1]}-256-centred"]
    draws = rng.integers(0, len(questions), (10000, len(questions)))
    for other in ("bm25", "untouched-768", "untouched-256-centred", "teacher"):
        if other in each:
            gap = 100 * (mine - each[other])
            report[f"gain_over_{other}"] = dict(mean=round(gap.mean(), 1), interval95=[round(x, 1) for x in np.percentile(gap[draws].mean(1), [2.5, 97.5])])
    # How well a score separates same-fault from different-fault texts, and where to draw the lines the site uses.
    s = np.concatenate(systems[f"{args.weights[-1]}-256-centred"])
    g = np.concatenate([q[3] for q in questions])
    report["score_by_grade"] = {str(k): dict(p10=round(float(np.percentile(s[g == k], 10)), 3), median=round(float(np.median(s[g == k])), 3), p90=round(float(np.percentile(s[g == k], 90)), 3)) for k in (0, 1, 2)}
    (EVIDENCE / "encoder.json").write_bytes((json.dumps(report, indent=1) + "\n").encode())
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
