# -*- coding: utf-8 -*-
"""双 Agent 联合训练骨架：共识更新 + 分歧待审 + 交替更新。"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .peer import PeerLoop


@dataclass
class JointConfig:
    consensus_weight: float = 1.0
    anchor_weight: float = 1.0
    peer_weight: float = 0.3
    alpha: float = 1.0
    alternating: bool = True
    max_rounds: int = 1


@dataclass
class JointStep:
    report: object
    updated: list[str]
    consensus_n: int
    pending_n: int
    skipped: str = ""
    history: list = field(default_factory=list)


class JointTrainer:
    """不直接持有模型：调用 agent.update_critic；生成器后续接。"""
    def __init__(self, agent_a, agent_b, *, config: JointConfig | None = None,
                 tolerance: float = 0.05):
        self.a = agent_a
        self.b = agent_b
        self.cfg = config or JointConfig()
        self.loop = PeerLoop(agent_a, agent_b, tolerance=tolerance)
        self.pending: list = []
        self.history: list = []

    def _targets(self, rows, *, anchor=None, side="a"):
        X, y = [], []
        for r in rows:
            x = np.asarray(r["features"], dtype=np.float64)
            own = float(r[side])
            peer = float(r["b" if side == "a" else "a"])
            # 保留自身判断，只吸收一部分 peer；避免两边收敛成同一个 critic
            t = (1.0 - self.cfg.peer_weight) * own + self.cfg.peer_weight * peer
            if anchor and r["index"] in anchor:
                t = float(anchor[r["index"]])
            X.append(x); y.append(t)
        return X, y

    def step(self, candidates, *, anchor=None) -> JointStep:
        rep = self.loop.step(candidates)
        self.pending.extend(rep.disagreements)
        if rep.collapsed:
            step = JointStep(rep, [], len(rep.consensus), len(rep.disagreements),
                             skipped="; ".join(rep.reasons))
            self.history.append(step)
            return step
        rows = rep.consensus
        if anchor:
            rows = rows + [r for r in rep.disagreements if r["index"] in anchor]
        if not rows:
            step = JointStep(rep, [], 0, len(rep.disagreements), skipped="无共识样本")
            self.history.append(step)
            return step
        X, y_a = self._targets(rows, anchor=anchor, side="a")
        X_b, y_b = self._targets(rows, anchor=anchor, side="b")
        updated = []
        # 交替更新：先 A 后 B；每步只调用对应 agent，避免同时改两份
        self.a.update_critic(X, y_a, alpha=self.cfg.alpha)
        updated.append(self.a.cfg.name)
        if not self.cfg.alternating:
            self.b.update_critic(X_b, y_b, alpha=self.cfg.alpha)
            updated.append(self.b.cfg.name)
        else:
            # 交替：下一步才更新 B；这里记录待更新
            self._pending_b = (X_b, y_b)
        step = JointStep(rep, updated, len(rows), len(rep.disagreements))
        self.history.append(step)
        return step

    def step_b(self):
        if not hasattr(self, "_pending_b"):
            return None
        X, y = self._pending_b
        self.b.update_critic(X, y, alpha=self.cfg.alpha)
        return self.b.cfg.name
