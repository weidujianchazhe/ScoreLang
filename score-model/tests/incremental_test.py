# -*- coding: utf-8 -*-
"""增量学习骨架：分类、记忆、稀疏门、更新门禁。"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parent.parent
for _p in (ROOT, ROOT / "model", ROOT / "model" / "incremental"):
    if str(_p) not in _sys.path:
        _sys.path.insert(0, str(_p))

import numpy as np
import categories as C
import gate as G
import memory as M
import routing as RT
import trainer as T

R = []
def check(name, cond, detail=""):
    R.append((name, bool(cond), detail))


reg = C.CategoryRegistry()
reg.add(C.Category("style:classical", "style", "古典"))
reg.add(C.Category("style:pop", "style", "流行"))
reg.add(C.Category("difficulty:hard", "difficulty", "难"))
check("I1 类别注册", len(reg.all("style")) == 2 and reg.get("style:pop").name == "流行")
try:
    reg.add(C.Category("style:classical", "style"))
    check("I2 重复类别拒绝", False)
except ValueError:
    check("I2 重复类别拒绝", True)

mem = M.ExemplarMemory(per_category=2)
for i in range(3):
    mem.add(M.Exemplar(f"g{i}", "style:classical", np.zeros(2), 1.0, True, float(i)))
mem.add(M.Exemplar("b1", "style:classical", np.zeros(2), 0.0, False, 2.0))
check("I3 好样本受保护", mem.protected_keys() == {"g2", "g1"})
check("I4 坏样本单独池", len(mem.bad("style:classical")) == 1)

g = G.SparseGate(4, 3, top_k=2, seed=1)
mask, w = g.activate(np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]))
check("I5 top-k 激活数", mask.sum(axis=1).tolist() == [2, 2])
check("I6 激活权重归一", np.allclose(w.sum(axis=1), 1.0, atol=1e-5))

tr = T.IncrementalTrainer(n_experts=4, policy=T.UpdatePolicy(freeze_shared=True, max_regression=0.02))
plan = tr.plan("style:pop", active_experts=[1, 3], n_new=10, n_bad=2)
check("I7 只更新激活专家", plan.update_experts == [1] and plan.freeze_shared)
check("I8 replay 预算", plan.replay_n >= 5)
ok, info = tr.regression_ok([0.8, 0.7], [0.79, 0.71])
check("I9 旧类别无回归", ok and info["worst_drop"] <= 0.02)
bad, _ = tr.regression_ok([0.8, 0.7], [0.6, 0.69])
check("I10 旧类别回归拒绝", not bad)

mix = M.Exemplar("mix1", "style:classical", np.zeros(2),
                 categories={"style:classical": 0.6, "style:jazz": 0.4})
mem2 = M.ExemplarMemory(per_category=4)
mem2.add(mix)
check("I11 混合风格进入多个类别",
      len(mem2.good("style:classical")) == 1 and len(mem2.good("style:jazz")) == 1)
prior = np.array([0.5, 0.5, 0.0, 0.0], dtype=np.float32)
mask3, w3 = g.activate(np.array([[0.0, 0.0, 0.0]]), prior=prior)
check("I12 先验混合门控", w3.sum() > 0.99 and mask3.sum() == 2)

# 路由门禁：新颖性 / 低置信 defer / 高置信 update
r = RT.PrototypeRouter(g, novelty_threshold=1.0, confidence_low=0.35, confidence_high=0.65)
r.add_prototype(0, np.zeros(3), radius=1.0)
d_new = r.decide(np.array([9.0, 9.0, 9.0]))
check("I13 新颖样本开新专家", d_new.action == "new_expert")
g2 = G.SparseGate(4, 3, top_k=2, seed=1)
g2.W[:] = 0.0
g2.b[:] = 0.0
r2 = RT.PrototypeRouter(g2, novelty_threshold=100.0, confidence_low=0.35, confidence_high=0.65)
r2.add_prototype(0, np.zeros(3))
d_defer = r2.decide(np.zeros(3), prior=np.array([0.5, 0.5, 0.0, 0.0]))
check("I14 低置信 defer", d_defer.action == "defer")
d_up = r2.decide(np.zeros(3), prior=np.array([1.0, 0.0, 0.0, 0.0]))
check("I15 高置信 update", d_up.action == "update")

ok1, _ = T.correction_allowed(T.Correction("x", "style:pop", "auto", 0.99, True))
ok2, _ = T.correction_allowed(T.Correction("x", "style:pop", "human", 0.9, False))
ok3, _ = T.correction_allowed(T.Correction("x", "style:pop", "pair", 0.9, True))
check("I16 auto 纠正拒绝", not ok1)
check("I17 无好目标纠正拒绝", not ok2)
check("I18 成对高置信纠正允许", ok3)

class _Rec:
    def __init__(self, key, cat, x):
        self.key, self.category, self.features = key, cat, np.asarray(x, dtype=np.float32)
        self.categories = None

r3 = RT.PrototypeRouter(G.SparseGate(4, 3, top_k=2, seed=2), novelty_threshold=1.0)
r3.fit_prototypes([_Rec("a", "style:classical", [0, 0, 0]),
                   _Rec("b", "style:pop", [1, 1, 0])])
check("I19 无训练自动建原型", len(r3.prototypes) == 2)
d_mix = r3.decide(np.array([0.5, 0.5, 0.0]))
check("I20 自动路由可给出动作", d_mix.action in ("update", "mixed_update", "defer"))

fail = [r for r in R if not r[1]]
for name, ok_, detail in R:
    if not ok_:
        print(f"[FAIL] {name} {detail}")
print("=" * 52)
print(f"共 {len(R)} 项：通过 {len(R) - len(fail)}，失败 {len(fail)}")
raise SystemExit(0 if not fail else 1)
