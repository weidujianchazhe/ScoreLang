# -*- coding: utf-8 -*-
"""无训练聚类：k-means + soft assignment。"""
from __future__ import annotations

import numpy as np


class KMeans:
    def __init__(self, k=4, *, seed=0, n_init=5):
        self.k = int(k)
        self.seed = int(seed)
        self.n_init = int(n_init)
        self.centers = None

    def fit(self, x):
        x = np.asarray(x, dtype=np.float64)
        if len(x) < self.k:
            raise ValueError(f"样本数 {len(x)} < k {self.k}")
        rng = np.random.default_rng(self.seed)
        best = None
        best_inertia = float("inf")
        for _ in range(self.n_init):
            c = x[rng.integers(0, len(x), self.k)].copy()
            for _ in range(50):
                d = ((x[:, None, :] - c[None, :, :]) ** 2).sum(2)
                lab = d.argmin(1)
                new = np.array([x[lab == i].mean(0) if np.any(lab == i)
                                else x[rng.integers(0, len(x))] for i in range(self.k)])
                if np.allclose(new, c):
                    break
                c = new
            inertia = float(((x - c[lab]) ** 2).sum())
            if inertia < best_inertia:
                best_inertia, best = inertia, (c.copy(), lab.copy())
        self.centers, self.labels = best
        self.inertia = best_inertia
        return self

    def predict(self, x):
        x = np.asarray(x, dtype=np.float64)
        return ((x[:, None, :] - self.centers[None, :, :]) ** 2).sum(2).argmin(1)

    def soft(self, x, *, temperature=1.0):
        x = np.asarray(x, dtype=np.float64)
        d = ((x[:, None, :] - self.centers[None, :, :]) ** 2).sum(2)
        z = -d / max(1e-6, temperature)
        z = z - z.max(1, keepdims=True)
        e = np.exp(z)
        return e / np.maximum(e.sum(1, keepdims=True), 1e-9)

    def stability(self, x, *, seed=1):
        """简单稳定性：换初始化后标签一致性。"""
        a = self.predict(x)
        b = KMeans(self.k, seed=seed, n_init=2).fit(x).predict(x)
        return float(np.mean(a == b))
