# -*- coding: utf-8 -*-
"""专家参数容器：可冻结、可混合前向；当前不做训练。"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class ExpertAdapter:
    name: str
    W: np.ndarray
    b: np.ndarray
    frozen: bool = False

    @classmethod
    def create(cls, name, dim, out_dim=1, *, seed=0):
        rng = np.random.default_rng(seed)
        return cls(name, rng.normal(0, 0.01, (dim, out_dim)).astype(np.float32),
                   np.zeros(out_dim, dtype=np.float32))

    def forward(self, x):
        return np.asarray(x, dtype=np.float32) @ self.W + self.b

    def state_dict(self):
        return {f"{self.name}.W": self.W, f"{self.name}.b": self.b}


class ExpertRegistry:
    def __init__(self):
        self._experts: dict[int, ExpertAdapter] = {}

    def add(self, idx: int, expert: ExpertAdapter):
        if idx in self._experts:
            raise ValueError(f"专家已存在：{idx}")
        self._experts[int(idx)] = expert

    def get(self, idx: int) -> ExpertAdapter:
        return self._experts[int(idx)]

    def freeze(self, idx: int):
        self.get(idx).frozen = True

    def freeze_all(self):
        for e in self._experts.values():
            e.frozen = True

    def unfreeze(self, idx: int):
        self.get(idx).frozen = False

    def mixture(self, x, ids, weights):
        if len(ids) != len(weights):
            raise ValueError("ids/weights 长度不一致")
        x = np.asarray(x, dtype=np.float32)
        out = None
        for i, w in zip(ids, weights):
            y = self.get(i).forward(x) * float(w)
            out = y if out is None else out + y
        if out is None:
            raise ValueError("没有激活专家")
        return out

    def state_dict(self):
        out = {}
        for i, e in sorted(self._experts.items()):
            out.update(e.state_dict())
        return out

    def __len__(self):
        return len(self._experts)
