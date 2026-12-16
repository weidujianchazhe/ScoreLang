# -*- coding: utf-8 -*-
"""多视图特征：标准化、加权、拼接。"""
from __future__ import annotations

import numpy as np


def zscore(x):
    x = np.asarray(x, dtype=np.float64)
    mu = x.mean(0)
    sd = x.std(0)
    sd[sd == 0] = 1.0
    return (x - mu) / sd


def stack_views(views: dict, weights: dict | None = None):
    """每个视图先标准化，再按权重拼接。"""
    names = list(views)
    mats = []
    for name in names:
        z = zscore(views[name])
        w = float((weights or {}).get(name, 1.0))
        mats.append(z * w)
    return np.concatenate(mats, axis=1), names


def pca(x, k=8):
    x = np.asarray(x, dtype=np.float64)
    x = x - x.mean(0)
    u, s, vt = np.linalg.svd(x, full_matrices=False)
    k = min(k, vt.shape[0])
    return x @ vt[:k].T, vt[:k]
