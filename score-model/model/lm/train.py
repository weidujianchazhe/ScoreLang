# -*- coding: utf-8 -*-
"""B 阶段训练入口（PyTorch）。

运行示例：
    python -m lm.train --pieces a.md b.s02 --out model/weights/lm_v001
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

import numpy as np

from .config import LMConfig
from .data import load_pieces, split_pieces, windows
from .model import build_model
from agent.spec import CONDITION_TOKENS
import tokenizer
import weights
# 避免与 score/ms/schema.py 的同名包冲突，训练配置直接使用稳定版本常量
TOKENIZER_VERSION = tokenizer.VOCAB_VERSION
FEATURE_VERSION = "s02-foundation-1"
INSTRUMENT_SCHEMA_VERSION = "inst-v1"
TECHNIQUE_SCHEMA_VERSION = "tech-v1"


def _torch():
    try:
        import torch
        return torch
    except Exception as e:
        raise RuntimeError("B 阶段需要 PyTorch：pip install torch") from e


def make_dataset(pieces, vocab, context, stride=1):
    torch = _torch()
    rows = []
    for p in pieces:
        ids = vocab.encode(p.tokens)
        for x, y in windows(ids, context=context, stride=stride):
            rows.append((x, y))
    return rows


class TokenDataset:
    def __init__(self, rows, pad_id):
        self.rows = rows
        self.pad_id = pad_id

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, i):
        return self.rows[i]


def collate(batch, pad_id):
    torch = _torch()
    xs, ys = zip(*batch)
    L = max(len(x) for x in xs)
    out = torch.full((len(xs), L), pad_id, dtype=torch.long)
    for i, x in enumerate(xs):
        out[i, :len(x)] = torch.tensor(x, dtype=torch.long)
    return out, torch.tensor(ys, dtype=torch.long)


def load_split(path, *, hierarchical=False):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return (load_pieces(data["train"], hierarchical=hierarchical),
            load_pieces(data["valid"], hierarchical=hierarchical))


def evaluate(model, pieces, vocab, cfg):
    torch = _torch()
    rows = make_dataset(pieces, vocab, cfg.context, max(1, cfg.context // 2))
    if not rows:
        return None
    lossf = torch.nn.CrossEntropyLoss()
    total, n = 0.0, 0
    with torch.no_grad():
        for x, y in rows:
            xb = torch.tensor([x], dtype=torch.long)
            yb = torch.tensor([y], dtype=torch.long)
            if hasattr(model, "forward_last"):
                logits = model.forward_last(xb)
                loss = lossf(logits, yb)
            else:
                loss = lossf(model(xb)[:, -1, :], yb)
            total += float(loss); n += 1
    return total / max(1, n)


def train(pieces, out_dir, cfg: LMConfig, *, stride=1, seed=0, valid_pieces=None,
          resume=None):
    torch = _torch()
    random.seed(seed); np.random.seed(seed); torch.manual_seed(seed)
    if resume:
        rp = Path(resume)
        if rp.is_dir():
            rp = rp / "perf_model.safetensors"
        tensors, old_cfg = weights.load_weights(rp)
        if old_cfg.get("vocab_version") != tokenizer.VOCAB_VERSION:
            raise ValueError(
                f"拒绝 resume 旧词表：{old_cfg.get('vocab_version')} != {tokenizer.VOCAB_VERSION}；"
                "请从头训练新版本")
        vocab = tokenizer.Vocab.load(rp.with_name("vocab.json"))
        cfg.vocab_size = len(vocab)
        model = build_model(cfg)
        model.load_state_dict({k: torch.tensor(v) for k, v in tensors.items()})
    else:
        vocab = tokenizer.Vocab.build([p.tokens for p in pieces], extra=CONDITION_TOKENS)
        cfg.vocab_size = len(vocab)
        model = build_model(cfg)
    rows = make_dataset(pieces, vocab, cfg.context, stride)
    ds = TokenDataset(rows, vocab.pad_id)
    opt = torch.optim.AdamW(model.parameters(), lr=cfg.lr)
    lossf = torch.nn.CrossEntropyLoss()
    loader = torch.utils.data.DataLoader(
        ds, batch_size=cfg.batch_size, shuffle=True,
        collate_fn=lambda b: collate(b, vocab.pad_id))
    history = []
    valid_loss = None
    for ep in range(cfg.epochs):
        for x, y in loader:
            opt.zero_grad()
            if hasattr(model, "forward_last"):
                logits = model.forward_last(x)
                loss = lossf(logits, y)
            else:
                loss = lossf(model(x)[:, -1, :], y)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            history.append(float(loss.detach()))
        if valid_pieces:
            valid_loss = evaluate(model, valid_pieces, vocab, cfg)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    vocab.save(out / "vocab.json")
    state = {k: v.detach().cpu().numpy().astype(np.float32)
             for k, v in model.state_dict().items()}
    weights.save_weights(out / "perf_model.safetensors", state, {
        "model_type": "causal_lm",
        **cfg.to_dict(),
        "stride": stride,
        "tokenizer_version": TOKENIZER_VERSION,
        "vocab_version": tokenizer.VOCAB_VERSION,
        "feature_version": FEATURE_VERSION,
        "instrument_schema_version": INSTRUMENT_SCHEMA_VERSION,
        "technique_schema_version": TECHNIQUE_SCHEMA_VERSION,
    })
    report = {"model_type": "causal_lm", "vocab_size": len(vocab),
              "tokenizer_version": TOKENIZER_VERSION,
              "vocab_version": tokenizer.VOCAB_VERSION,
              "feature_version": FEATURE_VERSION,
              "tokens": len(rows), "loss_last": history[-1] if history else None,
              "loss_first": history[0] if history else None,
              "valid_loss": valid_loss,
              "train_pieces": len(pieces),
              "valid_pieces": len(valid_pieces or [])}
    (out / "train_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1),
                                           encoding="utf-8")
    return report


def main(argv=None):
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--pieces", nargs="+")
    g.add_argument("--manifest")
    ap.add_argument("--out", required=True)
    ap.add_argument("--context", type=int, default=256)
    ap.add_argument("--stride", type=int, default=128)
    ap.add_argument("--epochs", type=int, default=1)
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--long-mode", action="store_true",
                    help="长曲按 Work/Movement 段切分")
    ap.add_argument("--resume", default=None, help="从已有 checkpoint 继续")
    args = ap.parse_args(argv)
    if args.manifest:
        pieces, valid = load_split(args.manifest, hierarchical=args.long_mode)
    else:
        pieces, valid = load_pieces(args.pieces, hierarchical=args.long_mode), None
    cfg = LMConfig(vocab_size=0, context=args.context, epochs=args.epochs, seed=args.seed)
    print(train(pieces, args.out, cfg, stride=args.stride, seed=args.seed,
                valid_pieces=valid, resume=args.resume))


if __name__ == "__main__":
    main()
