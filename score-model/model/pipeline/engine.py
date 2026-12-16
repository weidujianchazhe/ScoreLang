# -*- coding: utf-8 -*-
"""管线编排：记录 → 路由 → 计划 → 候选 → 评估 → 晋升/回滚。"""
from __future__ import annotations

from pathlib import Path

import numpy as np

import experts as E
import gate as G
import memory as M
import metrics
import routing as RT
import trainer as T
from records import Record, validate_records
from version_store import VersionStore


class Pipeline:
    def __init__(self, *, dim: int, out_dim: int = 1, n_experts: int = 4,
                 root="model/weights/versions", top_k: int = 2, seed: int = 0):
        self.dim = int(dim)
        self.registry = E.ExpertRegistry()
        for i in range(int(n_experts)):
            self.registry.add(i, E.ExpertAdapter.create(f"expert{i}", dim, out_dim, seed=seed + i))
        self.gate = G.SparseGate(int(n_experts), dim, top_k=top_k, seed=seed)
        self.router = RT.PrototypeRouter(self.gate)
        self.memory = M.ExemplarMemory()
        self.trainer = T.IncrementalTrainer(n_experts=int(n_experts))
        self.store = VersionStore(root)
        self.records: list[Record] = []
        self.decisions: list[RT.RoutingDecision] = []
        self.plans: list[T.UpdatePlan] = []

    def ingest(self, records: list[Record]) -> list[RT.RoutingDecision]:
        problems = validate_records(records)
        if problems:
            raise ValueError("记录不合法：" + "; ".join(problems))
        # 冷启动自动接线：按类别质心建原型，先有路由再谈专家训练
        self.router.fit_prototypes(records)
        out = []
        for r in records:
            self.records.append(r)
            self.memory.add(M.Exemplar(
                r.key, r.category, np.asarray(r.features, dtype=np.float32),
                r.target, r.good, r.weight, r.categories))
            d = self.router.decide(np.asarray(r.features, dtype=np.float32))
            p = self.trainer.plan(r.category, active_experts=d.active_experts,
                                  n_new=1, n_bad=0 if r.good else 1)
            self.decisions.append(d)
            self.plans.append(p)
            out.append(d)
        return out

    def predict(self, features, *, prior=None):
        x = np.asarray(features, dtype=np.float32)
        d = self.router.decide(x, prior=prior)
        if d.action == "defer":
            return None, d
        y = self.registry.mixture(x, d.active_experts, d.weights)
        return float(y.reshape(-1)[0]), d

    def evaluate(self, records: list[Record]) -> dict:
        ys, ps, cats = [], [], []
        for r in records:
            y, _ = self.predict(r.features)
            if y is None or r.target is None:
                continue
            ys.append(r.target)
            ps.append(y)
            cats.append(r.category)
        if not ys:
            return {"n": 0, "mae": None, "spearman": None}
        return {
            "n": len(ys),
            "mae": metrics.mae(ys, ps),
            "spearman": metrics.spearman(ys, ps),
            "by_category": {
                c: {"n": sum(1 for x in cats if x == c)}
                for c in sorted(set(cats))
            },
        }

    def snapshot(self, name: str, *, extra: dict | None = None) -> Path:
        cfg = {
            "model_type": "expert_mixture",
            "dim": self.dim,
            "n_experts": len(self.registry),
            "top_k": self.gate.top_k,
            **(extra or {}),
        }
        return self.store.save_candidate(name, self.registry.state_dict(), cfg)

    def promote(self, name: str):
        return self.store.promote(name)

    def rollback(self):
        return self.store.rollback()

    def summary(self) -> dict:
        actions = {}
        for d in self.decisions:
            actions[d.action] = actions.get(d.action, 0) + 1
        return {
            "records": len(self.records),
            "experts": len(self.registry),
            "decisions": actions,
            "memory": self.memory.counts(),
            "current": self.store.current(),
        }
