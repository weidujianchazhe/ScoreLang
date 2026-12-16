# -*- coding: utf-8 -*-
"""S02 辅助头 / 可选 adapter；只做参数容器，不替代 S02。"""
from __future__ import annotations

import numpy as np


class S02AuxHead:
    def __init__(self, dim, target_dim, *, alpha=1.0):
        self.dim = int(dim)
        self.target_dim = int(target_dim)
        self.alpha = float(alpha)
        self.mean = np.zeros(dim, dtype=np.float32)
        self.std = np.ones(dim, dtype=np.float32)
        self.y_mean = np.zeros(target_dim, dtype=np.float32)
        self.y_std = np.ones(target_dim, dtype=np.float32)
        self.coef = np.zeros((dim, target_dim), dtype=np.float32)
        self.intercept = np.zeros(target_dim, dtype=np.float32)

    def fit(self, X, Y):
        X = np.asarray(X, dtype=np.float64)
        Y = np.asarray(Y, dtype=np.float64)
        if X.ndim != 2 or Y.ndim != 2 or len(X) != len(Y):
            raise ValueError("X/Y 形状不一致")
        self.mean = X.mean(0).astype(np.float32)
        self.std = X.std(0).astype(np.float32); self.std[self.std == 0] = 1.0
        self.y_mean = Y.mean(0).astype(np.float32)
        self.y_std = Y.std(0).astype(np.float32); self.y_std[self.y_std == 0] = 1.0
        Z = (X - self.mean) / self.std
        T = (Y - self.y_mean) / self.y_std
        Zb = np.c_[np.ones(len(Z)), Z]
        reg = self.alpha * np.eye(Zb.shape[1]); reg[0, 0] = 0
        W = np.linalg.solve(Zb.T @ Zb + reg, Zb.T @ T)
        self.intercept = W[0].astype(np.float32)
        self.coef = W[1:].astype(np.float32)
        return self

    def predict(self, X):
        X = np.asarray(X, dtype=np.float64)
        Z = (X - self.mean) / self.std
        return (Z @ self.coef + self.intercept) * self.y_std + self.y_mean

    def state_dict(self):
        return {"mean": self.mean, "std": self.std,
                "y_mean": self.y_mean, "y_std": self.y_std,
                "coef": self.coef, "intercept": self.intercept}


class S02Adapter:
    """把 S02 target 向量压成低维 embedding（PCA 初始化，可后续训练）。"""
    def __init__(self, input_dim, out_dim=32):
        self.input_dim = int(input_dim)
        self.out_dim = int(out_dim)
        self.mean = np.zeros(input_dim, dtype=np.float32)
        self.components = np.zeros((out_dim, input_dim), dtype=np.float32)

    def fit(self, X):
        X = np.asarray(X, dtype=np.float64)
        self.mean = X.mean(0).astype(np.float32)
        Z = X - self.mean
        _u, _s, vt = np.linalg.svd(Z, full_matrices=False)
        k = min(self.out_dim, vt.shape[0])
        self.components = np.zeros((self.out_dim, self.input_dim), dtype=np.float32)
        self.components[:k] = vt[:k].astype(np.float32)
        return self

    def transform(self, X):
        X = np.asarray(X, dtype=np.float64)
        return ((X - self.mean) @ self.components.T).astype(np.float32)

    def state_dict(self):
        return {"mean": self.mean, "components": self.components}
