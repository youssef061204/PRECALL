"""Step 2: pool 20 candidates per question from three systems plus random ones, shuffled.
Every system is later scored on ordering the same pool, so none is judged on unlabelled results."""
import json
import re

import numpy as np
import torch
from common import GOLD, TEACHER, pl, sql, text
from encoder import Encoder
from transformers import AutoModel, AutoTokenizer

TASK = "Instruct: Given a car owner's description of a problem, find reports and service bulletins about the same fault\nQuery: "


def teach(texts, model, tokenizer, length=128, batch=64):
    order, out = np.argsort([-len(t) for t in texts], kind="stable"), None
    for start in range(0, len(order), batch):
        index = order[start:start + batch]
        tokens = tokenizer([texts[i] for i in index], padding=True, truncation=True, max_length=length, return_tensors="pt").to("cuda")
        with torch.inference_mode():
            vector = torch.nn.functional.normalize(model(**tokens).last_hidden_state[:, -1].float(), dim=-1).cpu().numpy()
        out = np.empty((len(texts), vector.shape[1]), np.float32) if out is None else out
        out[index] = vector
    return out


def load_teacher():
    return (AutoModel.from_pretrained(TEACHER, torch_dtype=torch.float16).cuda().eval(),
            AutoTokenizer.from_pretrained(TEACHER, padding_side="left"))


def words(value):
    return re.findall(r"[a-z0-9]+", value.lower())


def bm25(query, docs, k1=1.2, b=0.75):
    tokens = [words(d) for d in docs]
    mean = np.mean([len(t) for t in tokens])
    scores = np.zeros(len(docs))
    for w in set(words(query)):
        tf = np.array([t.count(w) for t in tokens])
        n = (tf > 0).sum()
        idf = np.log(1 + (len(docs) - n + .5) / (n + .5))
        scores += idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * np.array([len(t) for t in tokens]) / mean))
    return scores


def documents(vehicle, limit=3000):
    v = vehicle.replace("'", "''")
    c = sql(f"select odi::varchar as id, 'complaint' as kind, text from complaints join complaint_vehicles using (odi) where vehicle_id='{v}'"
            ).with_columns(text.fault("text")).drop("text")
    b = sql(f"select bulletin::varchar as id, 'bulletin' as kind, summary from bulletins join bulletin_vehicles using (bulletin) where vehicle_id='{v}' and summary is not null"
            ).with_columns(text.bulletin("summary")).drop("summary")
    r = sql(f"select distinct campaign as id, 'recall' as kind, defect as fault from recalls where campaign in (select action from actions where kind='recall' and vehicle_id='{v}')")
    return pl.concat([c, b, r]).unique("fault", keep="first").filter(pl.col("fault").str.len_chars() > 10).sort("kind", "id")


def main():
    queries, sources = json.loads((GOLD / "queries.json").read_text("utf8")), pl.read_parquet(GOLD / "sources.parquet")
    student, (teacher, tokenizer) = Encoder(), load_teacher()
    rng, rows = np.random.default_rng(7), []
    for n, (query, source) in enumerate(zip(queries, sources.iter_rows(named=True))):
        docs = documents(source["vehicle_id"]).filter(pl.col("id") != source["odi"])
        faults = docs["fault"].to_list()
        ranks = [np.argsort(-bm25(query, faults)), np.argsort(-(student.encode(faults) @ student.encode([query], query=True)[0])),
                 np.argsort(-(teach(faults, teacher, tokenizer) @ teach([TASK + query], teacher, tokenizer)[0]))]
        chosen = []
        for place in range(20):                      # take turns until 16 are chosen
            for ranking in ranks:
                if place < len(ranking) and ranking[place] not in chosen and len(chosen) < 16:
                    chosen.append(ranking[place])
        rest = np.setdiff1d(np.arange(len(faults)), chosen)
        chosen += list(rng.choice(rest, min(4, len(rest)), replace=False))
        for i in rng.permutation(chosen):
            rows.append(dict(q=n, vehicle_id=source["vehicle_id"], query=query, **docs.row(int(i), named=True)))
        print(n, len(faults), flush=True)
    pl.DataFrame(rows).with_row_index("pair").write_parquet(GOLD / "pairs.parquet")


if __name__ == "__main__":
    main()
