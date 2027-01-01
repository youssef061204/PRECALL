"""The fast lamp layout must place every lamp exactly where a full search of the panel would."""
import numpy as np
import pytest

from precall import field


def full_search(radii, w, h, step):
    """Looks at every spot for every lamp. Slow, and plainly right."""
    gx, gy = np.meshgrid(np.arange(step / 2, w, step), np.arange(step / 2, h, step))
    free = np.minimum(np.minimum(gx, w - gx), np.minimum(gy, h - gy))
    pull = np.hypot((gx - w / 2) / max(w, 1), (gy - h / 2) / max(h, 1))
    out = np.empty((len(radii), 2))
    for i in np.argsort(-radii, kind="stable"):
        cost = np.where(free >= radii[i], pull, np.inf)
        k = int(cost.argmin())
        if not np.isfinite(cost.flat[k]):
            return None
        out[i] = gx.flat[k], gy.flat[k]
        free = np.minimum(free, np.hypot(gx - out[i, 0], gy - out[i, 1]) - radii[i])
    return out


@pytest.mark.parametrize("seed", range(60))
def test_same_places_as_a_full_search(seed):
    rng = np.random.default_rng(seed)
    w, h = rng.uniform(20, 160, 2)
    radii = field.SPACING * np.sqrt(rng.integers(12, rng.choice([20, 200, 3000]), rng.integers(1, 90))) * 0.62 + field.GAP
    step = rng.choice([.6, 1.1, 1.7])
    fast, slow = field.pack(radii, w, h, step), full_search(radii, w, h, step)
    assert (fast is None) == (slow is None)
    assert fast is None or np.array_equal(fast, slow)


def test_layout_keeps_lamps_apart_and_in_their_district():
    rng = np.random.default_rng(1)
    counts, groups = rng.integers(12, 900, 300), rng.choice(["brakes", "engine", "other"], 300, p=[.3, .68, .02])
    place, boxes, size = field.layout(counts, groups, 1.25)
    radii = field.SPACING * np.sqrt(counts) * 0.62 + field.GAP
    apart = np.hypot(*(place[:, None] - place[None]).transpose(2, 0, 1)) - radii[:, None] - radii[None]
    assert apart[~np.eye(300, dtype=bool)].min() >= -1e-9
    for (x, y), r, g in zip(place, radii, groups):
        left, top, w, h = boxes[g]
        assert left + r <= x <= left + w - r and top + r <= y <= top + h - r
