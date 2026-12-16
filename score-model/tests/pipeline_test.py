# -*- coding: utf-8 -*-
"""无训练管线：记录 / 切分 / 专家 / 版本 / 指标 / 偏好契约。"""
from __future__ import annotations

import sys as _sys
import tempfile
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parent.parent
for _p in (ROOT, ROOT / "model", ROOT / "model" / "pipeline",
           ROOT / "model" / "incremental"):
    if str(_p) not in _sys.path:
        _sys.path.insert(0, str(_p))

import numpy as np
import experts as E
import metrics
import preference as P
import records as rec
import split as S
from engine import Pipeline
from version_store import VersionStore

R = []
def check(name, cond, detail=""):
    R.append((name, bool(cond), detail))


recs = [
    rec.Record("p1", "style:classical", [0.0, 0.0, 0.0, 0.0], 0.9, True, 1.0),
    rec.Record("p2", "style:classical", [0.1, 0.0, 0.0, 0.0], 0.8, True, 1.0),
    rec.Record("p3", "style:pop", [1.0, 1.0, 0.0, 0.0], 0.4, False, 2.0),
    rec.Record("p4", "style:pop", [0.9, 1.0, 0.0, 0.0], 0.5, True, 1.0),
]
check("P1 记录校验", not rec.validate_records(recs))

sp = S.split_records(recs, ratios=(0.5, 0.25, 0.25), seed=1)
S.assert_no_leakage(sp)
check("P2 切分无泄漏", sum(len(v) for v in sp.values()) == 4)
check("P3 按作品切分", all(len({r.key for r in v}) == len(v) for v in sp.values()))

reg = E.ExpertRegistry()
reg.add(0, E.ExpertAdapter.create("e0", 4, 1, seed=0))
reg.add(1, E.ExpertAdapter.create("e1", 4, 1, seed=1))
y = reg.mixture(np.zeros((2, 4)), [0, 1], [0.6, 0.4])
check("P4 混合前向", y.shape == (2, 1))
reg.freeze(0)
check("P5 冻结专家", reg.get(0).frozen and not reg.get(1).frozen)

with tempfile.TemporaryDirectory() as td:
    vs = VersionStore(td)
    p = Pipeline(dim=4, n_experts=4, root=td)
    ds = p.ingest(recs)
    check("P6 记录进入管线", len(ds) == 4 and p.summary()["experts"] == 4)
    p.snapshot("v001")
    p.promote("v001")
    check("P7 候选晋升", p.store.current() == "v001")
    p.snapshot("v002")
    p.promote("v002")
    check("P8 历史保留", p.rollback() == "v001")
    check("P9 回滚到旧版本", p.store.current() == "v001")

check("P10 MAE", abs(metrics.mae([1, 2], [1.1, 1.8]) - 0.15) < 1e-9)
check("P11 pairwise", metrics.pairwise_accuracy([2, 1], [1, 2]) == 0.5)
check("P12 BT loss 有限", np.isfinite(P.bt_loss([1.0], [0.0], prefer_a=True)))
check("P13 偏好准确率", P.preference_accuracy([2, 0], [1, 1], ["a", "b"]) == 1.0)

fail = [r for r in R if not r[1]]
for name, ok_, detail in R:
    if not ok_:
        print(f"[FAIL] {name} {detail}")
print("=" * 52)
print(f"共 {len(R)} 项：通过 {len(R) - len(fail)}，失败 {len(fail)}")
raise SystemExit(0 if not fail else 1)
