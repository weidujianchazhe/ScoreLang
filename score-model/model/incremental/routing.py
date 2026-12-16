# -*- coding: utf-8 -*-
"""路由门禁：置信度 + 新颖性 + 延迟更新。"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass
class Prototype:
    expert_id: int
    center: np.ndarray
    radius: float = 1.0


@dataclass
class RoutingDecision:
    active_experts: list[int]
    weights: list[float]
    confidence: float
    novelty: float
    action: str          # update / mixed_update / new_expert / defer
    reason: str = ""


class PrototypeRouter:
    """把稀疏门控的输出变成可执行的更新动作。"""
    def __init__(self, gate, *, novelty_threshold: float = 1.0,
                 confidence_low: float = 0.35, confidence_high: float = 0.65):
        self.gate = gate
        self.prototypes: dict[int, Prototype] = {}
        self.novelty_threshold = float(novelty_threshold)
        self.confidence_low = float(confidence_low)
        self.confidence_high = float(confidence_high)

    def add_prototype(self, expert_id: int, features, *, radius: float = 1.0):
        self.prototypes[int(expert_id)] = Prototype(
            int(expert_id), np.asarray(features, dtype=np.float32), float(radius))

    def fit_prototypes(self, records, *, category_to_expert=None):
        """无训练自动接线：按类别加权质心建原型。

        records 只需有 `.features` 和 `.category` / `.categories`。
        没有标签时可用聚类结果代替 category。
        """
        sums: dict[str, np.ndarray] = {}
        ws: dict[str, float] = {}
        for r in records:
            x = np.asarray(r.features, dtype=np.float32)
            cats = getattr(r, "categories", None)
            if not cats:
                cats = {getattr(r, "category", "unknown"): 1.0}
            total = sum(max(0.0, float(v)) for v in cats.values()) or 1.0
            for cid, v in cats.items():
                w = max(0.0, float(v)) / total
                sums[cid] = x * w if cid not in sums else sums[cid] + x * w
                ws[cid] = ws.get(cid, 0.0) + w
        for i, cid in enumerate(sorted(sums)):
            eid = (category_to_expert or {}).get(cid)
            if eid is None:
                eid = i % self.gate.n_experts
            center = sums[cid] / max(ws[cid], 1e-9)
            self.add_prototype(int(eid), center)
        return self.prototypes

    def _confidence(self, weights) -> float:
        w = np.asarray(weights, dtype=np.float64)
        w = w[w > 0]
        if len(w) <= 1:
            return 1.0
        ent = -float((w * np.log(w + 1e-9)).sum())
        return float(max(0.0, 1.0 - ent / np.log(len(w))))

    def _novelty(self, x) -> float:
        if not self.prototypes:
            return float("inf")
        x = np.asarray(x, dtype=np.float32)
        return float(min(np.linalg.norm(x - p.center) for p in self.prototypes.values()))

    def decide(self, features, *, prior=None) -> RoutingDecision:
        mask, w = self.gate.activate(features, prior)
        row = np.asarray(w, dtype=np.float32)[0]
        mask_row = np.asarray(mask, dtype=bool)[0]
        ids = np.flatnonzero(mask_row).tolist()
        weights = [float(row[i]) for i in ids]
        conf = self._confidence(row[mask_row])
        nov = self._novelty(features)

        if nov > self.novelty_threshold:
            action, reason = "new_expert", f"离最近原型 {nov:.3f} > {self.novelty_threshold}"
        elif conf < self.confidence_low:
            action, reason = "defer", f"置信度 {conf:.3f} 低，进入待审"
        elif conf < self.confidence_high:
            action, reason = "mixed_update", f"置信度 {conf:.3f}，混合更新"
        else:
            action, reason = "update", f"置信度 {conf:.3f}，更新激活专家"
        return RoutingDecision(ids, weights, conf, nov, action, reason)
