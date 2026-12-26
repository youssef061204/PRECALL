"""Turn text into vectors. The query side runs again, byte for byte, in the browser."""
import numpy as np
import torch
from transformers import AutoModel, AutoTokenizer

BASE = "MongoDB/mdbr-leaf-ir"
QUERY = "Represent this sentence for searching relevant passages: "


class Encoder(torch.nn.Module):
    def __init__(self, source=BASE, device=None):
        super().__init__()
        from sentence_transformers import SentenceTransformer
        model = SentenceTransformer(str(source), device="cpu")
        self.tokenizer = model.tokenizer
        self.body = model[0].auto_model
        self.pool = model[1].get_config_dict()
        self.pool = "cls" if "cls" in str(self.pool.get("pooling_mode")) or self.pool.get("pooling_mode_cls_token") else "mean"
        dense = [m for m in model if type(m).__name__ == "Dense"]
        self.dense = dense[0].linear if dense else torch.nn.Identity()
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.to(self.device).eval()

    def forward(self, input_ids, attention_mask, token_type_ids=None):
        states = self.body(input_ids=input_ids, attention_mask=attention_mask).last_hidden_state
        if self.pool == "cls":
            pooled = states[:, 0]
        else:
            mask = attention_mask.unsqueeze(-1).to(states.dtype)
            pooled = (states * mask).sum(1) / mask.sum(1).clamp(min=1e-9)
        return torch.nn.functional.normalize(self.dense(pooled), dim=-1)

    @torch.inference_mode()
    def encode(self, texts, dim=None, batch=256, length=192, query=False, log=False):
        """Vectors in input order. Texts are batched by length so little is wasted on padding."""
        texts = [QUERY + t if query else t for t in texts]
        order = np.argsort([-len(t) for t in texts], kind="stable")
        out = None
        for start in range(0, len(order), batch):
            index = order[start:start + batch]
            tokens = self.tokenizer([texts[i] for i in index], padding=True, truncation=True, max_length=length,
                                    return_tensors="pt").to(self.device)
            with torch.autocast(self.device, dtype=torch.float16, enabled=self.device == "cuda"):
                vectors = self(tokens["input_ids"], tokens["attention_mask"])
            vectors = vectors.float()
            if dim:
                vectors = torch.nn.functional.normalize(vectors[:, :dim], dim=-1)
            if out is None:
                out = np.empty((len(texts), vectors.shape[1]), np.float32)
            out[index] = vectors.cpu().numpy()
            if log and start // batch % 500 == 0:
                print(f"{start:,}/{len(texts):,}", flush=True)
        return out
