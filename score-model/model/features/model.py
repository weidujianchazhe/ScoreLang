# -*- coding: utf-8 -*-
"""C 阶段：feature_vector → 质量分数的线性基线。"""
from __future__ import annotations

import numpy as np


class RidgeModel:
    def __init__(self, alpha: float = 1.0):
        self.alpha = float(alpha)
        self.mean = None
        self.std = None
        self.coef = None
        self.intercept = 0.0

    def fit(self, X, y):
        X = np.asarray(X, dtype=np.float64)
        y = np.asarray(y, dtype=np.float64).reshape(-1)
        if X.ndim != 2 or len(X) != len(y):
            raise ValueError("X/y 维度不一致")
        self.mean = X.mean(axis=0)
        self.std = X.std(axis=0)
        self.std[self.std == 0] = 1.0
        Z = (X - self.mean) / self.std
        Zb = np.c_[np.ones(len(Z)), Z]
        reg = self.alpha * np.eye(Zb.shape[1])
        reg[0, 0] = 0.0
        w = np.linalg.solve(Zb.T @ Zb + reg, Zb.T @ y)
        self.intercept = float(w[0])
        self.coef = w[1:].astype(np.float32)
        return self

    def predict(self, X):
        if self.coef is None:
            raise RuntimeError("模型未训练")
        X = np.asarray(X, dtype=np.float64)
        Z = (X - self.mean) / self.std
        return (Z @ self.coef + self.intercept).astype(np.float32)

    def state_dict(self):
        return {"coef": self.coef, "intercept": np.array([self.intercept], dtype=np.float32),
                "mean": self.mean.astype(np.float32), "std": self.std.astype(np.float32)}

    def load_state(self, tensors):
        self.coef = np.asarray(tensors["coef"], dtype=np.float32)
        self.intercept = float(np.asarray(tensors["intercept"]).reshape(-1)[0])
        self.mean = np.asarray(tensors["mean"], dtype=np.float64)
        self.std = np.asarray(tensors["std"], dtype=np.float64)
        return self
