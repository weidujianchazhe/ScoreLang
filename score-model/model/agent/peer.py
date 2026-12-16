# -*- coding: utf-8 -*-
"""双 Agent 互评循环：共识 / 分歧 / 外部评价。"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

try:
    from . import diversity as D
except ImportError:
    import diversity as D


@dataclass
class PeerReport:
    n: int
    scores_a: list
    scores_b: list
    consensus: list
    disagreements: list
    correlation: float | None
    disagreement_rate: float
    collapsed: bool
    reasons: list


class PeerLoop:
    def __init__(self, agent_a, agent_b, *, tolerance: float = 0.05):
        self.a = agent_a
        self.b = agent_b
        self.tolerance = float(tolerance)

    def _features(self, candidates):
        return [c.features if hasattr(c, "features") else c for c in candidates]

    def step(self, candidates=None):
        if candidates is None:
            raise ValueError("当前需要显式候选；生成器接入后再自动生成")
        xs = self._features(candidates)
        sa = self.a.critique(xs)
        sb = self.b.critique(xs)
        consensus, disagreements = [], []
        for i, (x, ya, yb) in enumerate(zip(xs, sa, sb)):
            row = {"index": i, "features": x, "a": ya, "b": yb,
                   "diff": abs(ya - yb)}
            if row["diff"] <= self.tolerance:
                consensus.append(row)
            else:
                disagreements.append(row)
        col = D.collapse(sa, sb)
        return PeerReport(len(xs), sa, sb, consensus, disagreements,
                          col["correlation"], col["disagreement"],
                          col["collapsed"], col["reasons"])

    def cross_evaluate(self, candidates):
        xs = self._features(candidates)
        return {"a_on_b": self.a.critique(xs), "b_on_a": self.b.critique(xs)}
