"""How often a real question is refused, and how often nonsense is accepted, at each limit. Copies web/src/engine/match.ts."""
import base64
import gzip
import json

import numpy as np
from common import EVIDENCE, GOLD, ROOT, pl
from embed import load

from precall.faults import VECTORS, centred
from precall.publish import slug

OFF = ["my cat is stuck in a tree", "how do I bake sourdough bread", "best restaurants in Toledo", "the neighbour's dog keeps barking", "what is the capital of Peru", "I love this car, it is great",
       "how much is this car worth", "my phone will not charge at home", "write me a poem about autumn", "is it going to rain tomorrow", "where can I buy cheap shoes", "how do I change my address",
       "my laptop screen is cracked", "hello", "asdf qwer zxcv", "who won the game last night", "my knee hurts when I run", "divorce lawyer near me", "the kitchen sink is leaking", "homework help with algebra"]
CASES = ["2017-ford-escape", "2018-honda-cr-v", "2014-jeep-grand-cherokee", "2021-tesla-model-3", "2007-toyota-camry"]
PLAIN = {"2017-ford-escape": ["back up camera is black", "lug nuts swollen", "tailgate opens by itself", "steering went heavy", "paint is coming off the hood"],
         "2018-honda-cr-v": ["brakes slam on by themselves", "smells like gas inside", "steering sticks on the highway", "no heat in winter", "battery keeps dying"],
         "2014-jeep-grand-cherokee": ["headrest popped open", "rolls away after I park it", "seat belt won't go back in", "oil leaking on driveway", "shakes when braking"],
         "2021-tesla-model-3": ["slams on the brakes for no reason", "screen goes black", "no heat", "steering wheel yoke feels loose", "clunk from the front wheels"],
         "2007-toyota-camry": ["dashboard is sticky", "burns oil between changes", "car took off on its own", "sun visor falls down", "water leaks on the passenger floor"]}


def unpack(value, bits):
    raw = np.frombuffer(base64.b64decode(value), np.uint8)
    v = (raw.astype(np.int8) if bits == 8 else np.stack([(raw & 15).astype(np.int8) - 8, (raw >> 4).astype(np.int8) - 8], 1).reshape(-1)).reshape(-1, 256).astype(np.float32)
    return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)


def best(name, q):
    car = json.loads(gzip.decompress((ROOT / "web/public/data/car" / f"{name}.gz").read_bytes()))
    centre, report = unpack(car["vc"], 8) @ q, unpack(car["vr"], 4) @ q
    case = np.array([r["c"] for r in car["reports"]])
    total = [.5 * centre[c] + .5 * np.sort(report[case == c])[::-1][:3].mean() if (case == c).any() else centre[c] for c in range(len(car["cases"]))]
    return (float(max(total)), car["cases"][int(np.argmax(total))]["name"]) if total else (0.0, "")


encoder, mean = load("encoder"), np.load(VECTORS / "mean.npy")
embed = lambda texts: centred(encoder.encode(texts, dim=256, query=True), mean)      # noqa: E731
real = [(slug(v), q) for v, q in pl.read_parquet(GOLD / "pairs.parquet").unique("q").sort("q").select("vehicle_id", "query").iter_rows()]
real = [r for r in real if (ROOT / "web/public/data/car" / f"{r[0]}.gz").exists()]
mine = [(c, q) for c, qs in PLAIN.items() for q in qs]
off = [(c, q) for c in CASES for q in OFF]
got = {k: [best(c, v) for (c, _), v in zip(rows, embed([q for _, q in rows]))] for k, rows in (("real", real), ("plain", mine), ("off", off))}
for (c, q), (s, n) in list(zip(mine, got["plain"])) + list(zip(real, got["real"])):
    print(f"{s:.2f} {c[:24]:24s} {q[:60]:60s} -> {n}")
print("worst nonsense:", sorted(((round(s, 2), q, n) for (_, q), (s, n) in zip(off, got["off"])), reverse=True)[:8])
rate = lambda k, t: round(100 * float(np.mean([s >= t for s, _ in got[k]])), 1)     # noqa: E731
table = [dict(limit=t, owners_questions_answered=rate("real", t), short_questions_answered=rate("plain", t), nonsense_answered=rate("off", t)) for t in (.2, .22, .24, .26, .28, .3, .35, .4, .45)]
for t in table:
    print(t)
(EVIDENCE / "limits.json").write_bytes((json.dumps(dict(command="uv run --group train python train/limits_eval.py", questions=dict(owners=len(real), short=len(mine), nonsense=len(off)), table=table), indent=1) + "\n").encode())
