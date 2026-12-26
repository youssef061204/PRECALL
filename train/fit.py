"""Distil the teacher's ordering of same-car texts into the small encoder.

For each question the student must reproduce the teacher's preference over 24 texts about the same
car (KL divergence of softmaxed similarities). In-batch contrast keeps the rest of the space in
shape, and both losses are also applied to the first 256 numbers, which is what gets published."""
import argparse
import json
import time

import numpy as np
import torch
from common import EVIDENCE, WORK, pl
from encoder import QUERY, Encoder
from torch.nn.functional import cross_entropy, kl_div, log_softmax, normalize, softmax

DIMS = (768, 256)


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--lists", default="lists")
    args.add_argument("--out", default="encoder")
    args.add_argument("--epochs", type=int, default=3)
    args.add_argument("--groups", type=int, default=6)
    args.add_argument("--lr", type=float, default=1e-4)
    args.add_argument("--teacher-temp", type=float, default=0.05)
    args.add_argument("--temp", type=float, default=0.05)
    args.add_argument("--limit", type=int)
    args = args.parse_args()
    torch.manual_seed(0)
    data = pl.read_parquet(WORK / f"{args.lists}.parquet")
    held, train = data[:200], data[200:200 + args.limit] if args.limit else data[200:]
    model = Encoder()
    model.train()
    decay = [p for n, p in model.named_parameters() if p.ndim > 1]
    rest = [p for n, p in model.named_parameters() if p.ndim <= 1]
    optimiser = torch.optim.AdamW([dict(params=decay, weight_decay=.01), dict(params=rest, weight_decay=0)], lr=args.lr)
    steps = args.epochs * (len(train) // args.groups)
    schedule = torch.optim.lr_scheduler.OneCycleLR(optimiser, args.lr, total_steps=steps + 1, pct_start=.1)
    scaler = torch.amp.GradScaler()

    def tokens(texts, length):
        return model.tokenizer(texts, padding=True, truncation=True, max_length=length, return_tensors="pt").to("cuda")

    def loss_of(rows):
        questions = [QUERY + q for r in rows for q in r["questions"]]
        docs, per = [d for r in rows for d in r["docs"]], [len(r["docs"]) for r in rows]
        with torch.autocast("cuda", dtype=torch.float16):
            q = model(*[tokens(questions, 64)[k] for k in ("input_ids", "attention_mask")])
            d = model(*[tokens(docs, 128)[k] for k in ("input_ids", "attention_mask")])
        q, d = q.float(), d.float()
        total, agree = 0, []
        for dim in DIMS:
            qs, ds = normalize(q[:, :dim], dim=-1), normalize(d[:, :dim], dim=-1)
            sims, start = qs @ ds.T, 0
            for i, (row, n) in enumerate(zip(rows, per)):
                asked = len(row["questions"])
                teacher = torch.tensor(row["scores"], device="cuda").view(asked, n)
                mine = sims[i * asked:(i + 1) * asked, start:start + n]
                total = total + kl_div(log_softmax(mine / args.temp, -1), softmax(teacher / args.teacher_temp, -1),
                                       reduction="batchmean") / len(rows)
                agree.append((mine.argmax(-1) == teacher.argmax(-1)).float().mean().item())
                start += n
            # The first two questions of each car have their own complaint at places 0 and 1.
            starts = np.cumsum([0] + per[:-1])
            own = torch.tensor([s + k for s in starts for k in (0, 1)], device="cuda")
            which = torch.tensor([i * len(r["questions"]) + k for i, r in enumerate(rows) for k in (0, 1)], device="cuda")
            total = total + .2 * cross_entropy(sims[which] / .05, own)
        return total / len(DIMS), float(np.mean(agree))

    def check():
        model.eval()
        with torch.inference_mode():
            out = [loss_of(held[i:i + 6].to_dicts()) for i in range(0, len(held), 6)]
        model.train()
        return [round(float(np.mean([float(o[k]) for o in out])), 4) for k in (0, 1)]

    history, start, step = [dict(step=0, held_out=check())], time.time(), 0
    print(history, flush=True)
    rng = np.random.default_rng(0)
    for epoch in range(args.epochs):
        order = rng.permutation(len(train))
        for at in range(0, len(order) - args.groups + 1, args.groups):
            loss, _ = loss_of(train[order[at:at + args.groups]].to_dicts())
            optimiser.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.unscale_(optimiser)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(optimiser)
            scaler.update()
            schedule.step()
            step += 1
            if step % 250 == 0:
                history.append(dict(step=step, held_out=check(), seconds=round(time.time() - start)))
                print(history[-1], flush=True)
    history.append(dict(step=step, held_out=check(), seconds=round(time.time() - start)))
    print(history[-1])
    torch.save({k: v.half().cpu() for k, v in model.state_dict().items()}, WORK / f"{args.out}.pt")
    (WORK / f"{args.out}.json").write_text(json.dumps(dict(args=vars(args), history=history)))


if __name__ == "__main__":
    main()
