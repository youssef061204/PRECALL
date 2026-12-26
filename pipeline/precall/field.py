"""Lay every case out as a lamp on the instrument panel, one point of light per report.

Parts of the car get rectangular districts sized by their reports (a squarified treemap). Within a
district the largest lamps go in first, each as near the middle as it fits. Two layouts are made, for
wide and tall screens. Points need no coordinates: the n-th report of a case sits at a fixed place on a
sunflower spiral, so lamps grow outwards and nothing already lit ever moves.

field.bin, little-endian:
  u32 cases, points; i32 first day (days since 1970)
  per case   f32 x, y (wide), f32 x, y (tall), u32 start, u32 count, u8 group, u8 flags, u16 zero
  per point  u16 days since the first day, sorted within each case
"""
import concurrent.futures as cf
import struct

import numpy as np

SPACING = 1.0           # distance between neighbouring points, in panel units
GAP = 1.6
RISING, WARNING = 1, 2


def treemap(sizes, x, y, w, h):
    """Rectangles in the order given (largest first), kept close to square."""
    out, sizes = [], list(sizes)
    scale = w * h / sum(sizes)
    areas, i = [s * scale for s in sizes], 0
    while i < len(areas):
        side, row = min(w, h), [areas[i]]
        worst = lambda r: max(max(side**2 * a / sum(r)**2, sum(r)**2 / (side**2 * a)) for a in r)      # noqa: E731
        while i + len(row) < len(areas) and worst(row + [areas[i + len(row)]]) <= worst(row):
            row.append(areas[i + len(row)])
        depth, at = sum(row) / side, 0.0
        for a in row:
            length = a / depth
            out.append((x, y + at, depth, length) if w >= h else (x + at, y, length, depth))
            at += length
        if w >= h:
            x, w = x + depth, w - depth
        else:
            y, h = y + depth, h - depth
        i += len(row)
    return out


def pack(radii, w, h, step):
    """Greedy: largest first, each at the free spot nearest the middle. Returns None if they do not fit."""
    gx, gy = np.meshgrid(np.arange(step / 2, w, step), np.arange(step / 2, h, step))
    free = np.minimum(np.minimum(gx, w - gx), np.minimum(gy, h - gy))      # distance to the nearest obstacle
    pull = np.hypot((gx - w / 2) / max(w, 1), (gy - h / 2) / max(h, 1))
    out = np.empty((len(radii), 2))
    for i in np.argsort(-radii, kind="stable"):
        r = radii[i]
        cost = np.where(free >= r, pull, np.inf)
        k = int(cost.argmin())
        if not np.isfinite(cost.flat[k]):
            return None
        cx, cy = gx.flat[k], gy.flat[k]
        out[i] = cx, cy
        free = np.minimum(free, np.hypot(gx - cx, gy - cy) - r)
    return out


def layout(counts, groups, aspect):
    """Panel positions for every case, and each district's rectangle."""
    radii = SPACING * np.sqrt(counts) * 0.62 + GAP
    names, inverse = np.unique(groups, return_inverse=True)
    need = np.bincount(inverse, weights=np.pi * radii**2)
    order = np.argsort(-need)
    slack = 1.32
    while slack < 4:
        area = need.sum() * slack
        height = (area / aspect) ** .5
        width = height * aspect
        place, boxes, good = np.empty((len(counts), 2)), {}, True
        # Small districts pack less tightly, so give them a little more.
        for g, (x, y, w, h) in zip(order, treemap(need[order] ** .97, 0, 0, width, height)):
            at = np.where(inverse == g)[0]
            inside = pack(radii[at], w - 4, h - 4, max(.6, (w * h / 90000) ** .5))
            if inside is None:
                good = False
                break
            place[at] = inside + (x + 2, y + 2)
            boxes[str(names[g])] = [round(v, 1) for v in (x, y, w, h)]
        if good:
            return place, boxes, (width, height)
        slack *= 1.06
    raise RuntimeError("the lamps do not fit")


def write(path, cases):
    """cases: list of dicts with days (sorted int array since 1970), group, flags; returns the json side-car."""
    counts = np.array([len(c["days"]) for c in cases])
    groups = np.array([c["group"] for c in cases])
    names = sorted(set(groups))
    with cf.ProcessPoolExecutor(2) as pool:
        (wide, wide_boxes, wide_size), (tall, tall_boxes, tall_size) = pool.map(layout, [counts] * 2, [groups] * 2, [1.25, 0.95])
    first = min(int(c["days"][0]) for c in cases)
    starts = np.concatenate([[0], np.cumsum(counts)[:-1]])
    head = np.zeros(len(cases), np.dtype([("p", "<f4", 4), ("start", "<u4"), ("count", "<u4"), ("group", "u1"), ("flags", "u1"), ("zero", "<u2")]))
    head["p"] = np.hstack([wide, tall])
    head["start"], head["count"] = starts, counts
    head["group"] = [names.index(g) for g in groups]
    head["flags"] = [c["flags"] for c in cases]
    days = np.concatenate([np.asarray(c["days"]) - first for c in cases]).astype("<u2")
    path.write_bytes(struct.pack("<IIi", len(cases), len(days), first) + head.tobytes() + days.tobytes())
    return dict(points=len(days), groups=names, wide=dict(size=wide_size, boxes=wide_boxes), tall=dict(size=tall_size, boxes=tall_boxes))
