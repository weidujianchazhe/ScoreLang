# -*- coding: utf-8 -*-
"""增量更新策略：只更新激活专家；旧类别回归则拒绝晋升。"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass
class UpdatePolicy:
    freeze_shared: bool = True
    replay_ratio: float = 0.5
    protect_good: bool = True
    max_regression: float = 0.02
    update_top_k: int = 1


@dataclass
class UpdatePlan:
    category: str
    active_experts: list[int]
    update_experts: list[int]
    freeze_shared: bool
    replay_n: int
    corrections_n: int
    allowed: bool = True
    reason: str = ""


class IncrementalTrainer:
    """不执行具体模型训练；只给出可执行、可审计的更新计划。"""
    def __init__(self, *, n_experts: int, policy: UpdatePolicy | None = None):
        self.n_experts = int(n_experts)
        self.policy = policy or UpdatePolicy()

    def plan(self, category: str, *, active_experts: list[int],
             n_new: int, n_bad: int) -> UpdatePlan:
        active = [i for i in active_experts if 0 <= i < self.n_experts]
        if not active:
            return UpdatePlan(category, [], [], self.policy.freeze_shared,
                              0, n_bad, False, "没有激活专家")
        update = active[: self.policy.update_top_k]
        replay = int(round(max(0, n_new) * self.policy.replay_ratio))
        return UpdatePlan(
            category=category,
            active_experts=active,
            update_experts=update,
            freeze_shared=self.policy.freeze_shared,
            replay_n=max(replay, n_bad if self.policy.protect_good else 0),
            corrections_n=int(n_bad),
            allowed=True,
            reason="只更新激活专家；共享层冻结" if self.policy.freeze_shared else "共享层可更新",
        )

    def regression_ok(self, old_scores, new_scores) -> tuple[bool, dict]:
        old = np.asarray(old_scores, dtype=np.float64)
        new = np.asarray(new_scores, dtype=np.float64)
        if old.shape != new.shape:
            raise ValueError("old/new 维度不一致")
        drop = old - new
        worst = float(drop.max()) if len(drop) else 0.0
        return worst <= self.policy.max_regression, {
            "worst_drop": worst,
            "mean_drop": float(drop.mean()) if len(drop) else 0.0,
            "max_regression": self.policy.max_regression,
        }


@dataclass
class Correction:
    key: str
    category: str
    source: str          # human / pair / rule / auto
    confidence: float
    has_positive_target: bool = False
    reason: str = ""


def correction_allowed(c: Correction, *, min_conf: float = 0.7) -> tuple[bool, str]:
    """“差”必须有外部证据；auto/低置信只能进待审。"""
    if c.source not in ("human", "pair", "rule"):
        return False, "来源不是 human/pair/rule，进待审"
    if c.confidence < min_conf:
        return False, f"置信度 {c.confidence:.2f} < {min_conf}"
    if not c.has_positive_target:
        return False, "只有坏样本，没有好目标；只能避免，不能学成好"
    return True, "允许作为纠正样本"

