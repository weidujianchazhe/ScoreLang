# -*- coding: utf-8 -*-
"""按作品切分；禁止按音符随机切。"""
from __future__ import annotations

import hashlib


def _bucket(key: str, seed: int) -> float:
    h = hashlib.sha256(f"{seed}:{key}".encode("utf-8")).hexdigest()
    return int(h[:12], 16) / float(16 ** 12)


def split_records(records, *, ratios=(0.7, 0.15, 0.15), seed: int = 0):
    if abs(sum(ratios) - 1.0) > 1e-6:
        raise ValueError("ratios 必须和为 1")
    train, valid, test = [], [], []
    for r in records:
        b = _bucket(r.key, seed)
        if b < ratios[0]:
            train.append(r)
        elif b < ratios[0] + ratios[1]:
            valid.append(r)
        else:
            test.append(r)
    return {"train": train, "valid": valid, "test": test}


def assert_no_leakage(split: dict) -> None:
    seen = {}
    for name, rows in split.items():
        for r in rows:
            if r.key in seen and seen[r.key] != name:
                raise ValueError(f"作品泄漏：{r.key} 同时在 {seen[r.key]} 和 {name}")
            seen[r.key] = name
