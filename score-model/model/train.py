# -*- coding: utf-8 -*-
"""最小训练范式：token bigram 基线。

用途：验证词表、数据集、训练循环、权重格式能闭环。
不是最终模型；后续 transformer/偏好模型沿用同一格式。
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

import tokenizer
import weights


def train_bigram(scores, out_dir, *, min_count: int = 0) -> dict:
    seqs = [tokenizer.tokenize(s) for s in scores]
    vocab = tokenizer.Vocab.build(seqs)
    v = len(vocab)
    counts = np.zeros((v, v), dtype=np.float64)
    for seq in seqs:
        ids = vocab.encode(seq)
        for a, b in zip(ids, ids[1:]):
            counts[a, b] += 1
    if min_count:
        counts[counts < min_count] = 0
    # 行归一化后的 log 概率；空行保持 -inf 风险，用 0 兜底
    row = counts.sum(axis=1, keepdims=True)
    probs = np.divide(counts, row, out=np.zeros_like(counts), where=row > 0)
    logits = np.log(probs + 1e-9).astype(np.float32)

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    vocab_path = out / "vocab.json"
    vocab.save(vocab_path)
    weight_path = out / "perf_model.safetensors"
    weights.save_weights(
        weight_path,
        {"bigram.logits": logits},
        {
            "model_type": "token_bigram",
            "vocab_size": v,
            "vocab_version": tokenizer.VOCAB_VERSION,
            "feature_version": None,
            "objective": "next_token",
        },
    )
    report = {
        "model_type": "token_bigram",
        "vocab_size": v,
        "sequences": len(seqs),
        "tokens": int(sum(len(s) for s in seqs)),
        "min_count": min_count,
        "weights": str(weight_path),
        "config": str(weight_path.with_suffix(".config.json")),
        "vocab": str(vocab_path),
    }
    (out / "train_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1),
                                           encoding="utf-8")
    return report


def next_token_distribution(path, token: str):
    tensors, cfg = weights.load_weights(path)
    v = tokenizer.Vocab.load(Path(path).with_name("vocab.json"))
    logits = tensors["bigram.logits"]
    if token not in v.stoi:
        return []
    row = logits[v.stoi[token]]
    order = np.argsort(row)[::-1][:8]
    return [(v.itos[i], float(row[i])) for i in order if i < len(v.itos)]
