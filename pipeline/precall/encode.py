"""Vectors for records that arrived since the last run, on an ordinary CPU.

The first full pass is made on a GPU by train/embed.py. After that a day brings a few hundred texts.
New rows go at the end, so a complaint keeps its place in line and its case.
"""
import os

import numpy as np
import onnxruntime
import polars as pl
from tokenizers import Tokenizer

from . import text
from .db import sql
from .paths import DATA

VECTORS, MODEL = DATA / "vectors", DATA / "model"
QUERIES = dict(
    bulletins=("bulletin", "select bulletin, summary as t from bulletins where length(summary) > 10 order by bulletin", text.bulletin),
    recalls=("campaign", "select campaign, concat_ws(' ', defect, consequence) as t from recalls where defect is not null order by campaign", text.recall),
    complaints=("odi", "select odi, text as t from complaints where text is not null order by received, odi", text.fault))


class Encoder:
    def __init__(self):
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = os.cpu_count() // 2 or 1
        self.session = onnxruntime.InferenceSession(MODEL / "encoder.onnx", options, providers=["CPUExecutionProvider"])
        self.tokenizer = Tokenizer.from_file(str(MODEL / "tokenizer.json"))

    def encode(self, texts, length=128, batch=64):
        """Unit rows of 256 numbers, in input order."""
        out = np.empty((len(texts), 256), np.float32)
        self.tokenizer.enable_truncation(length)
        self.tokenizer.enable_padding()
        order = np.argsort([-len(t) for t in texts], kind="stable")
        for at in range(0, len(order), batch):
            index = order[at:at + batch]
            tokens = self.tokenizer.encode_batch([texts[i] for i in index])
            out[index] = self.session.run(None, dict(input_ids=np.array([t.ids for t in tokens], np.int64), attention_mask=np.array([t.attention_mask for t in tokens], np.int64)))[0]
        return out


def _append(name, ids, rows):
    """Add rows to a stored matrix without reading it all into memory. Vectors first, ids last: a stopped run is simply redone."""
    path, listed = VECTORS / f"{name}.npy", VECTORS / f"{name}.parquet"
    old = np.load(path, mmap_mode="r")
    known = pl.read_parquet(listed)
    part = VECTORS / f"{name}.part.npy"
    new = np.lib.format.open_memmap(part, "w+", np.float16, (known.height + len(rows), 256))
    for at in range(0, known.height, 100000):
        end = min(at + 100000, known.height)
        new[at:end] = old[at:end]
    new[known.height:] = rows
    new.flush()
    del new, old
    os.replace(part, path)
    fresh = VECTORS / f"{name}.part.parquet"
    pl.concat([known, ids.cast(known.schema)]).write_parquet(fresh)
    os.replace(fresh, listed)


def update():
    """Returns how many rows were added to each matrix."""
    encoder, added = None, {}
    for name, (key, query, clean) in QUERIES.items():
        new = sql(query).join(pl.read_parquet(VECTORS / f"{name}.parquet"), on=key, how="anti", maintain_order="left")
        added[name] = new.height
        if new.height:
            encoder = encoder or Encoder()
            new = new.with_columns(clean("t"))
            _append(name, new.select(key), encoder.encode(new["fault"].to_list()))
    return added
