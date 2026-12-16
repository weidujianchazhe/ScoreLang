# -*- coding: utf-8 -*-
"""稀疏分类激活：按类别先验 + 特征只激活 top-k 专家。"""
from __future__ import annotations

import numpy as np


class SparseGate:
    def __init__(self, n_experts: int, dim: int, *, top_k: int = 2, seed: int = 0):
        self.n_experts = int(n_experts)
        self.dim = int(dim)
        self.top_k = max(1, min(int(top_k), self.n_experts))
        rng = np.random.default_rng(seed)
        self.W = rng.normal(0, 0.01, size=(self.n_experts, self.dim)).astype(np.float32)
        self.b = np.zeros(self.n_experts, dtype=np.float32)

    def scores(self, x, prior=None):
        x = np.asarray(x, dtype=np.float32)
        if x.ndim == 1:
            x = x[None, :]
        s = x @ self.W.T + self.b
        if prior is not None:
            p = np.asarray(prior, dtype=np.float32)
            if p.ndim == 1:
                p = np.tile(p, (s.shape[0], 1))
            p = np.clip(p, 0, None)
            p = p / np.maximum(p.sum(axis=1, keepdims=True), 1e-9)
            s = s + np.log(p + 1e-9)
        return s

    def activate(self, x, prior=None):
        """返回 (mask, weights)：mask [B,E] bool，weights [B,E] 归一化。

        `prior` 可以是单首曲子的风格分布，也可以是逐样本矩阵。
        混合风格不会被硬切：top-k 内按 softmax 混合。
        """
        s = self.scores(x, prior)
        order = np.argsort(-s, axis=1)[:, :self.top_k]
        mask = np.zeros_like(s, dtype=bool)
        rows = np.arange(s.shape[0])[:, None]
        mask[rows, order] = True
        z = np.where(mask, s, -1e9)
        z = z - z.max(axis=1, keepdims=True)
        e = np.exp(z) * mask
        w = e / np.maximum(e.sum(axis=1, keepdims=True), 1e-9)
        return mask, w.astype(np.float32)

    def active_ids(self, x, prior=None):
        mask, _ = self.activate(x, prior)
        return [np.flatnonzero(row).tolist() for row in mask]
