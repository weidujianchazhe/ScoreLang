# -*- coding: utf-8 -*-
"""技法多标签头：S02 local features → technique labels。"""
from __future__ import annotations

import numpy as np


class TechniqueHead:
    def __init__(self, input_dim, labels, *, alpha=1.0):
        self.input_dim = int(input_dim)
        self.labels = list(labels)
        self.alpha = float(alpha)
        self.mean = np.zeros(input_dim, dtype=np.float32)
        self.std = np.ones(input_dim, dtype=np.float32)
        self.coef = np.zeros((input_dim, len(self.labels)), dtype=np.float32)
        self.intercept = np.zeros(len(self.labels), dtype=np.float32)

    def fit(self, X, Y):
        X = np.asarray(X, dtype=np.float64)
        Y = np.asarray(Y, dtype=np.float64)
        self.mean = X.mean(0).astype(np.float32)
        self.std = X.std(0).astype(np.float32); self.std[self.std == 0] = 1.0
        Z = (X - self.mean) / self.std
        Zb = np.c_[np.ones(len(Z)), Z]
        reg = self.alpha * np.eye(Zb.shape[1]); reg[0, 0] = 0
        W = np.linalg.solve(Zb.T @ Zb + reg, Zb.T @ Y)
        self.intercept = W[0].astype(np.float32)
        self.coef = W[1:].astype(np.float32)
        return self

    def predict_scores(self, X):
        X = np.asarray(X, dtype=np.float64)
        Z = (X - self.mean) / self.std
        return Z @ self.coef + self.intercept

    def predict(self, X, threshold=0.0):
        scores = self.predict_scores(X)
        return [[self.labels[j] for j, v in enumerate(row) if v >= threshold]
                for row in scores]

    def state_dict(self):
        return {"mean": self.mean, "std": self.std,
                "coef": self.coef, "intercept": self.intercept}
