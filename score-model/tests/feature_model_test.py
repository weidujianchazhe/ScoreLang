# -*- coding: utf-8 -*-
"""C 特征模型基线：拟合 / 预测 / 权重保存。"""
from __future__ import annotations

import sys as _sys
import tempfile
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parent.parent
for _p in (ROOT, ROOT / "model", ROOT / "model" / "features",
           ROOT / "model" / "pipeline"):
    if str(_p) not in _sys.path:
        _sys.path.insert(0, str(_p))

import numpy as np
import metrics
import weights
from features.model import RidgeModel

R = []
def check(name, cond, detail=""):
    R.append((name, bool(cond), detail))


rng = np.random.default_rng(2)
X = rng.normal(size=(30, 5))
y = 0.7 * X[:, 0] - 0.2 * X[:, 1] + 0.1
m = RidgeModel(alpha=0.1).fit(X, y)
p = m.predict(X)
check("C1 形状", p.shape == (30,))
check("C2 拟合误差", metrics.mae(y, p) < 0.05, str(metrics.mae(y, p)))
check("C3 相关", (metrics.spearman(y, p) or 0) > 0.95)

with tempfile.TemporaryDirectory() as td:
    wp = _Path(td) / "perf_model.safetensors"
    weights.save_weights(wp, m.state_dict(), {"model_type": "feature_ridge"})
    t, cfg = weights.load_weights(wp)
    m2 = RidgeModel().load_state(t)
    check("C4 权重保存", cfg["model_type"] == "feature_ridge")
    check("C5 加载后预测一致", np.allclose(p, m2.predict(X), atol=1e-5))
    check("C6 权重校验", weights.validate_weights(wp)["ok"])

check("C7 MAE 接口", abs(metrics.mae([1, 2], [1.5, 2.5]) - 0.5) < 1e-9)
try:
    RidgeModel().predict(X)
    _untrained = False
except RuntimeError:
    _untrained = True
check("C8 未训练报错", _untrained)

fail = [r for r in R if not r[1]]
for name, ok_, detail in R:
    if not ok_:
        print(f"[FAIL] {name} {detail}")
print("=" * 52)
print(f"共 {len(R)} 项：通过 {len(R) - len(fail)}，失败 {len(fail)}")
raise SystemExit(0 if not fail else 1)
