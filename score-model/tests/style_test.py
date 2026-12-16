# -*- coding: utf-8 -*-
"""弱标签/聚类/命名/自适应匹配（训练前可跑）。"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parent.parent
for _p in (ROOT, ROOT / "model", ROOT / "model" / "style"):
    if str(_p) not in _sys.path:
        _sys.path.insert(0, str(_p))

import numpy as np
from style.adaptive import AdaptiveTaxonomy
from style.cluster import KMeans
from style.features import stack_views
from style.naming import NamingTable, candidate_name
from style.taxonomy import Taxonomy, match_clusters

R = []
def check(name, cond, detail=""):
    R.append((name, bool(cond), detail))


rng = np.random.default_rng(0)
centers = np.array([[0, 0], [5, 0], [0, 5]], dtype=float)
X = np.vstack([centers[i] + rng.normal(0, 0.2, (10, 2)) for i in range(3)])
km = KMeans(3, seed=1).fit(X)
check("S1 聚类数量", len(km.centers) == 3)
check("S2 簇心接近", min(np.linalg.norm(km.centers - c, axis=1).min() for c in centers) < 1.0)
soft = km.soft(X[:3], temperature=0.1)
check("S3 soft 归一", np.allclose(soft.sum(1), 1.0))
check("S4 稳定性接口", 0 <= km.stability(X) <= 1)

v = {"a": X, "b": X[:, :1]}
z, names = stack_views(v, {"a": 1.0, "b": 0.5})
check("S5 多视图拼接", z.shape == (30, 3) and names == ["a", "b"])

old = Taxonomy("v0")
for i, c in enumerate(km.centers):
    old.add(f"c{i}", c, name=f"style{i}")
new_centers = {f"n{i}": c + np.array([0.01, 0.0]) for i, c in enumerate(km.centers[::-1])}
mapping = match_clusters(old, new_centers, threshold=0.8)
check("S6 旧→新匹配", len(mapping) == 3)
ad = AdaptiveTaxonomy(old)
new = ad.fit(new_centers, version="v1")
check("S7 名称迁移", all(new.clusters[nid].name for nid in new.clusters))
check("S8 旧 ID 作为别名", any("c0" in new.names.aliases(nid) for nid in new.clusters))

tab = NamingTable(); tab.set("c1", "古典-钢琴", aliases=["classical-piano"])
check("S9 名称解析", tab.resolve("classical-piano") == "c1")
check("S10 候选命名", "density" in candidate_name([3, 0], ["density", "x"]))

fail = [r for r in R if not r[1]]
for name, ok_, detail in R:
    if not ok_:
        print(f"[FAIL] {name} {detail}")
print("=" * 52)
print(f"共 {len(R)} 项：通过 {len(R) - len(fail)}，失败 {len(fail)}")
raise SystemExit(0 if not fail else 1)
