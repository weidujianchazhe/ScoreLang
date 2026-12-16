# -*- coding: utf-8 -*-
"""Critic head：线性评分头，可复制。"""
from __future__ import annotations

import numpy as np


class LinearCritic:
    def __init__(self, coef=None, intercept=0.0, mean=None, std=None, indices=None):
        self.indices = None if indices is None else [int(i) for i in indices]
        self.coef = None if coef is None else np.asarray(coef, dtype=np.float32).copy()
        self.intercept = float(intercept)
        self.mean = None if mean is None else np.asarray(mean, dtype=np.float64).copy()
        self.std = None if std is None else np.asarray(std, dtype=np.float64).copy()

    def fit(self, X, y, alpha=1.0):
        X = np.asarray(X, dtype=np.float64)
        y = np.asarray(y, dtype=np.float64).reshape(-1)
        idx = list(range(X.shape[1])) if self.indices is None else self.indices
        Xs = X[:, idx]
        self.mean = X.mean(0)
        self.std = X.std(0); self.std[self.std == 0] = 1.0
        Z = (Xs - self.mean[idx]) / self.std[idx]
        Zb = np.c_[np.ones(len(Z)), Z]
        reg = alpha * np.eye(Zb.shape[1]); reg[0, 0] = 0
        w = np.linalg.solve(Zb.T @ Zb + reg, Zb.T @ y)
        self.intercept = float(w[0])
        self.coef = np.zeros(X.shape[1], dtype=np.float32)
        self.coef[idx] = w[1:]
        return self

    def predict(self, X):
        if self.coef is None:
            raise RuntimeError("critic 未训练")
        X = np.asarray(X, dtype=np.float64)
        return (X - self.mean) / self.std @ self.coef + self.intercept

    def clone(self):
        return LinearCritic(self.coef, self.intercept, self.mean, self.std, self.indices)

    def state_dict(self):
        if self.coef is None:
            raise RuntimeError("critic 未训练")
        return {"coef": self.coef,
                "intercept": np.array([self.intercept], dtype=np.float32),
                "mean": self.mean.astype(np.float32),
                "std": self.std.astype(np.float32)}

    @classmethod
    def from_state(cls, tensors, indices=None):
        """从 C 特征模型的 state_dict 接回评分头。"""
        return cls(
            coef=tensors["coef"],
            intercept=float(np.asarray(tensors["intercept"]).reshape(-1)[0]),
            mean=tensors["mean"],
            std=tensors["std"],
            indices=indices,
        )
