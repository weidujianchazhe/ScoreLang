# -*- coding: utf-8 -*-
"""离线指标：MAE / Spearman / pairwise accuracy。"""
from __future__ import annotations

import numpy as np


def mae(y_true, y_pred) -> float:
    y_true = np.asarray(y_true, dtype=np.float64)
    y_pred = np.asarray(y_pred, dtype=np.float64)
    return float(np.mean(np.abs(y_true - y_pred)))


def rankdata(a):
    a = np.asarray(a, dtype=np.float64)
    order = np.argsort(a)
    ranks = np.empty(len(a), dtype=np.float64)
    ranks[order] = np.arange(1, len(a) + 1)
    vals, inv, cnt = np.unique(a, return_inverse=True, return_counts=True)
    for i in range(len(vals)):
        idx = np.where(inv == i)[0]
        ranks[idx] = ranks[idx].mean()
    return ranks


def spearman(a, b) -> float | None:
    a = np.asarray(a, dtype=np.float64)
    b = np.asarray(b, dtype=np.float64)
    if len(a) < 3 or np.std(a) == 0 or np.std(b) == 0:
        return None
    return float(np.corrcoef(rankdata(a), rankdata(b))[0, 1])


def pairwise_accuracy(scores_a, scores_b, *, higher_is_better=True) -> float:
    a = np.asarray(scores_a, dtype=np.float64)
    b = np.asarray(scores_b, dtype=np.float64)
    if a.shape != b.shape:
        raise ValueError("scores 维度不一致")
    if higher_is_better:
        return float(np.mean(a > b))
    return float(np.mean(a < b))
