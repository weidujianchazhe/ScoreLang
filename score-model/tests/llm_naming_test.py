# -*- coding: utf-8 -*-
"""大模型命名方案：证据、JSON 校验、回退。"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parent.parent
for _p in (ROOT, ROOT / "model"):
    if str(_p) not in _sys.path:
        _sys.path.insert(0, str(_p))

import numpy as np
from style.llm_naming import ClusterEvidence, LLMNamer, build_prompt, validate_result
from style.taxonomy import Taxonomy

R = []
def check(name, cond, detail=""):
    R.append((name, bool(cond), detail))


ev = ClusterEvidence("c0", np.array([3.0, 0.1]), ["density", "span"],
                     ["piece-1", "piece-2"], {"n": 2})
prompt = build_prompt([ev], version="v0")
check("N1 prompt 含证据", "density" in prompt and "c0" in prompt)
check("N2 prompt 要求 JSON", "JSON" in prompt)

valid = '[{"cluster_id":"c0","name":"高密度钢琴","aliases":["dense-piano"],"description":"密度高","confidence":0.8,"evidence":["density"]}]'
rows = validate_result(__import__("json").loads(valid), [ev])
check("N3 合法结果", len(rows) == 1 and rows[0]["name"] == "高密度钢琴")

bad = '[{"cluster_id":"nope","name":"x","confidence":0.9}]'
check("N4 未知簇丢弃", validate_result(__import__("json").loads(bad), [ev]) == [])

n = LLMNamer(lambda p: valid, version="v0")
t = Taxonomy("v0"); t.add("c0", ev.centroid)
n.apply(t, [ev])
check("N5 名称/别名写入", t.names.name("c0") == "高密度钢琴"
      and "dense-piano" in t.names.aliases("c0"))

n2 = LLMNamer(lambda p: "not json", version="v0")
out = n2.name([ev])
check("N6 坏输出回退", out and out[0]["name"] != "高密度钢琴")

fail = [r for r in R if not r[1]]
for name, ok_, detail in R:
    if not ok_:
        print(f"[FAIL] {name} {detail}")
print("=" * 52)
print(f"共 {len(R)} 项：通过 {len(R) - len(fail)}，失败 {len(fail)}")
raise SystemExit(0 if not fail else 1)
