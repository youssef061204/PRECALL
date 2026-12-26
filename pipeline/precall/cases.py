"""Group complaints about the same fault into cases, in the order they arrived.

Each complaint joins the most similar case for its model, or starts a new one. When two cases have
grown into the same thing, the newer one is folded into the older. Every decision uses only what had
arrived by then, so the state on any past date is exactly what a run on that date would have produced.
"""
import numpy as np

JOIN = 0.35          # similarity to a case's average needed to join it
MERGE = 0.65         # similarity between two averages at which they are one fault


def group(vectors, join=JOIN, merge=MERGE):
    """vectors: unit rows in arrival order. Returns a case number per row; numbers are never reused."""
    n, dim = vectors.shape
    total = np.zeros((256, dim), np.float32)      # sum of members
    unit, size = np.zeros_like(total), np.zeros(256, np.int64)
    used, label = 0, np.empty(n, np.int32)
    for i, v in enumerate(vectors):
        best = -1
        if used:
            scores = unit[:used] @ v
            best = int(scores.argmax())
            # The average of one or two texts is noisier, so ask slightly less of it.
            if scores[best] < join - (0.04 if size[best] < 3 else 0):
                best = -1
        if best < 0:
            if used == len(total):
                total, unit = (np.concatenate([a, np.zeros_like(a)]) for a in (total, unit))
                size = np.concatenate([size, np.zeros_like(size)])
            best, used = used, used + 1
        total[best] += v
        size[best] += 1
        unit[best] = total[best] / np.linalg.norm(total[best])
        label[i] = best
        if size[best] >= 5 and used > 1:
            near = unit[:used] @ unit[best]
            near[best] = -1
            near[size[:used] < 5] = -1
            other = int(near.argmax())
            if near[other] >= merge:
                old, new = min(best, other), max(best, other)
                total[old] += total[new]
                size[old] += size[new]
                unit[old] = total[old] / np.linalg.norm(total[old])
                unit[new], size[new] = 0, 0
                label[:i + 1][label[:i + 1] == new] = old
    return label
