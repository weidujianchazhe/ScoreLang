# -*- coding: utf-8 -*-
"""把 B 的 causal LM 包成 Agent 可调用的生成器。"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from lm.config import LMConfig
from lm.model import build_model
import tokenizer
import weights


class LMGenerator:
    def __init__(self, model, vocab, *, device="cpu"):
        self.model = model
        self.vocab = vocab
        self.device = device

    @classmethod
    def from_checkpoint(cls, weight_path, vocab_path=None, *, device="cpu"):
        import torch
        tensors, cfg = weights.load_weights(weight_path)
        vocab = tokenizer.Vocab.load(vocab_path or Path(weight_path).with_name("vocab.json"))
        keys = {k: cfg[k] for k in ("d_model", "n_heads", "n_layers", "context",
                                    "dropout") if k in cfg}
        lm = build_model(LMConfig(vocab_size=len(vocab), **keys))
        lm.load_state_dict({k: torch.tensor(v) for k, v in tensors.items()})
        lm.to(device).eval()
        return cls(lm, vocab, device=device)

    def generate(self, prompt_tokens, *, max_new_tokens=64, temperature=1.0, top_k=8,
                 stop_on_eos=True):
        torch = __import__("torch")
        ids = self.vocab.encode(prompt_tokens)
        x = torch.tensor([ids], dtype=torch.long, device=self.device)
        out = ids[:]
        with torch.no_grad():
            for _ in range(max_new_tokens):
                logits = self.model(x[:, -self.model.cfg.context:])[:, -1, :]
                logits = logits / max(1e-6, temperature)
                if top_k:
                    k = min(int(top_k), logits.shape[-1])
                    v, _ = torch.topk(logits, k)
                    logits[logits < v[:, [-1]]] = -1e9
                probs = torch.softmax(logits, dim=-1)
                nxt = torch.multinomial(probs, 1)
                out.append(int(nxt.item()))
                x = torch.cat([x, nxt], dim=1)
                if stop_on_eos and out[-1] == self.vocab.stoi["<eos>"]:
                    break
        return self.vocab.decode(out)
