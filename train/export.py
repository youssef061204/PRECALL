"""Write the encoder as an 8-bit ONNX file for the browser, and measure what that costs."""
import argparse
import hashlib
import json

import numpy as np
import onnx
import onnxruntime
import torch
from common import DATA, EVIDENCE, ROOT, WORK, sql, text
from encoder import QUERY, Encoder
from onnx import helper, numpy_helper

DIM = 256
MODEL = ROOT / "web" / "public" / "model"


class Small(torch.nn.Module):
    """The published encoder: 256 numbers, with the average complaint taken away so that only what is
    particular about a text is left."""

    def __init__(self, encoder):
        super().__init__()
        self.encoder = encoder
        self.register_buffer("mean", torch.tensor(np.load(DATA / "vectors" / "mean.npy")))

    def forward(self, input_ids, attention_mask):
        unit = torch.nn.functional.normalize
        return unit(unit(self.encoder(input_ids, attention_mask)[:, :DIM], dim=-1) - self.mean, dim=-1)


class Raw(torch.nn.Module):
    """The same encoder before the average is taken away, for the daily job that adds new records."""

    def __init__(self, encoder):
        super().__init__()
        self.encoder = encoder

    def forward(self, input_ids, attention_mask):
        return torch.nn.functional.normalize(self.encoder(input_ids, attention_mask)[:, :DIM], dim=-1)


def shrink(source, target):
    """Store large weights as 8-bit integers, one scale per row, and widen them again on loading.

    The arithmetic stays in full precision. Rounding the activations too (the usual "dynamic"
    recipe) made the same file give different vectors on different machines."""
    model = onnx.load(source)
    graph, extra, nodes = model.graph, [], []
    for item in list(graph.initializer):
        value = numpy_helper.to_array(item)
        if value.dtype != np.float32 or value.ndim != 2 or value.size < 10000:
            continue
        scale = np.maximum(np.abs(value).max(1), 1e-12) / 127
        graph.initializer.remove(item)
        extra += [numpy_helper.from_array(np.round(value / scale[:, None]).astype(np.int8), item.name + "_i8"),
                  numpy_helper.from_array(scale.astype(np.float32), item.name + "_scale"),
                  numpy_helper.from_array(np.zeros(len(scale), np.int8), item.name + "_zero")]
        nodes.append(helper.make_node("DequantizeLinear", [item.name + s for s in ("_i8", "_scale", "_zero")], [item.name], axis=0))
    graph.initializer.extend(extra)
    kept = list(graph.node)
    del graph.node[:]
    graph.node.extend(nodes + kept)
    onnx.checker.check_model(model)
    onnx.save(model, target)


def run(session, tokenizer, texts):
    out = []
    for value in texts:
        t = tokenizer(value, truncation=True, max_length=96, return_tensors="np")
        out.append(session.run(None, {"input_ids": t["input_ids"].astype(np.int64), "attention_mask": t["attention_mask"].astype(np.int64)})[0][0])
    return np.stack(out)


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--weights")
    args = args.parse_args()
    encoder = Encoder(device="cpu")
    if args.weights:
        encoder.load_state_dict({k: v.float() for k, v in torch.load(WORK / f"{args.weights}.pt").items()})
    encoder.body.config._attn_implementation = "eager"
    sample = encoder.tokenizer(["losing coolant", "it shakes at speed on the highway"], padding=True, return_tensors="pt")
    full = WORK / "full.onnx"
    torch.onnx.export(Small(encoder).eval(), (sample["input_ids"], sample["attention_mask"]), full,
                      input_names=["input_ids", "attention_mask"], output_names=["vector"], opset_version=17, dynamo=False,
                      dynamic_axes={k: {0: "batch", 1: "length"} for k in ("input_ids", "attention_mask")} | {"vector": {0: "batch"}})
    daily = DATA / "model"
    daily.mkdir(exist_ok=True)
    torch.onnx.export(Raw(encoder).eval(), (sample["input_ids"], sample["attention_mask"]), daily / "encoder.onnx",
                      input_names=["input_ids", "attention_mask"], output_names=["vector"], opset_version=17, dynamo=False,
                      dynamic_axes={k: {0: "batch", 1: "length"} for k in ("input_ids", "attention_mask")} | {"vector": {0: "batch"}})
    encoder.tokenizer.backend_tokenizer.save(str(daily / "tokenizer.json"))
    small = WORK / "small.onnx"
    shrink(full, small)
    texts = [QUERY + t[:200] for t in sql("select text from complaints order by hash(odi || 'export') limit 300").with_columns(text.fault("text"))["fault"]]
    a, b = (run(onnxruntime.InferenceSession(p), encoder.tokenizer, texts) for p in (full, small))
    with torch.inference_mode():
        t = np.stack([Small(encoder)(**{k: v for k, v in encoder.tokenizer(x, truncation=True, max_length=96, return_tensors="pt").items() if k != "token_type_ids"})[0].numpy() for x in texts[:50]])
    data = small.read_bytes()
    version = hashlib.sha256(data).hexdigest()[:10]
    MODEL.mkdir(parents=True, exist_ok=True)
    for old in MODEL.glob("*"):
        old.unlink()
    (MODEL / f"encoder.{version}.onnx").write_bytes(data)
    words = sorted(encoder.tokenizer.get_vocab().items(), key=lambda kv: kv[1])
    assert [i for _, i in words] == list(range(len(words)))
    (MODEL / f"vocab.{version}.txt").write_bytes("\n".join(w for w, _ in words).encode())
    report = dict(command="uv run --group train python train/export.py --weights encoder", version=version, weights=args.weights, dim=DIM,
                  megabytes=round(len(data) / 2**20, 2), onnx_vs_pytorch_min_cosine=round(float((a[:50] * t).sum(1).min()), 5),
                  int8_vs_float_cosine=dict(mean=round(float((a * b).sum(1).mean()), 4), min=round(float((a * b).sum(1).min()), 4)))
    (ROOT / "web" / "src" / "model.json").write_text(json.dumps(dict(version=version, bytes=len(data), dim=DIM)) + "\n")
    (EVIDENCE / "export.json").write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(report, indent=1))
    # Cases for the browser test: the same text must give the same ids and the same vector.
    cases = [dict(text=x[len(QUERY):], ids=encoder.tokenizer(x, truncation=True, max_length=96)["input_ids"], vector=[round(float(z), 6) for z in v])
             for x, v in zip(texts[:60], b[:60])]
    odd = ["naïve café — “smart quotes” ½ 日本語 test", "won't   start\t\n!!", "x" * 120, "P0300/P0301", "$4,500.00 @ 80,000mi", "it’s 100% dead…"]
    cases += [dict(text=x, ids=encoder.tokenizer(QUERY + x, truncation=True, max_length=96)["input_ids"], vector=[round(float(z), 6) for z in v]) for x, v in zip(odd, run(onnxruntime.InferenceSession(small), encoder.tokenizer, [QUERY + x for x in odd]))]
    (ROOT / "web" / "tests" / "parity.json").write_text(json.dumps(cases), encoding="utf8")


if __name__ == "__main__":
    main()
