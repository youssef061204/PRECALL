"""Vectors for every complaint, bulletin and recall. About 20 minutes on a laptop GPU, once per model."""
import argparse

import numpy as np
import torch
from common import WORK, pl, text
from encoder import Encoder

from precall.db import sql
from precall.paths import DATA

DIM, SLICE = 256, 65536


def load(weights, device=None):
    encoder = Encoder(device=device)
    if weights:
        encoder.load_state_dict({k: v.float() for k, v in torch.load(WORK / f"{weights}.pt").items()})
    return encoder


def store(encoder, name, ids, texts):
    folder = DATA / "vectors"
    folder.mkdir(exist_ok=True)
    out = np.lib.format.open_memmap(folder / f"{name}.part.npy", "w+", np.float16, (len(texts), DIM))
    for at in range(0, len(texts), SLICE):
        out[at:at + SLICE] = encoder.encode(texts[at:at + SLICE].to_list(), dim=DIM, length=128, batch=384)
        print(f"{name} {min(at + SLICE, len(texts)):,}/{len(texts):,}", flush=True)
    out.flush()
    del out
    (folder / f"{name}.part.npy").replace(folder / f"{name}.npy")
    ids.write_parquet(folder / f"{name}.parquet")


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--weights")
    args.add_argument("--only", nargs="*", default=["bulletins", "recalls", "complaints"])
    args = args.parse_args()
    encoder, only = load(args.weights), args.only
    if "bulletins" in only:
        b = sql("select bulletin, summary from bulletins where length(summary) > 10 order by bulletin").with_columns(text.bulletin("summary"))
        store(encoder, "bulletins", b.select("bulletin"), b["fault"])
    if "recalls" in only:
        r = sql("select campaign, concat_ws(' ', defect, consequence) as t from recalls where defect is not null order by campaign").with_columns(text.recall("t"))
        store(encoder, "recalls", r.select("campaign"), r["fault"])
    if "complaints" in only:
        # In arrival order, which is also the order cases are formed in.
        c = sql("select odi, text from complaints where text is not null order by received, odi").with_columns(text.fault("text")).drop("text")
        store(encoder, "complaints", c.select("odi"), c["fault"])


if __name__ == "__main__":
    main()
