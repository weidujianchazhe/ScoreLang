# -*- coding: utf-8 -*-
"""意图核对：把「想表达什么」与测量表里的数对齐（只报符合/偏离，不判好坏）。

输入是 `s02_measures.describe()` 的结果（测量表），不是分数。
每个意图层给三个字段：target / measured / status（符合 / 偏离 / 无法判断）。
"""
from __future__ import annotations


def _get(d, *path):
    cur = d
    for k in path:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(k)
    return cur


def compare(intent: dict, measures: dict) -> dict:
    """intent → 每层 {target, measured, status, why}。

    intent 支持（都可省略）：
      structure:  {"balanced": True}
      expression: {"expectation": 0.0..1.0, "release_late": True}
      ending:     {"stagger_voices": True}
      technique:  {"density": "low" | "medium" | "high"}
    """
    facts = (measures or {}).get("facts") or {}
    out = {"layers": {}, "note": "只判断「是否符合意图」，不判断曲子好坏"}

    def layer(name, target, measured, ok, why=""):
        out["layers"][name] = {
            "target": target, "measured": measured,
            "status": "无法判断" if measured is None else ("符合" if ok else "偏离"),
            "why": why,
        }

    s = (intent or {}).get("structure") or {}
    if "balanced" in s:
        cv = _get(facts, "sections", "length_cv")
        layer("structure", s, cv,
              cv is not None and cv <= 0.5,
              "段长变异系数 ≤0.5 视为均衡（越均衡不一定越好，只是符合意图）")

    e = (intent or {}).get("expression") or {}
    if "expectation" in e:
        peak = _get(facts, "sections", "tension_peak_at")
        tgt = float(e["expectation"])
        layer("expression", e, peak,
              peak is not None and peak >= tgt * 0.9,
              "张力峰值位置（0=开头,1=结尾）：靠后 = 期待更久")
    if e.get("release_late") is True:
        fall = _get(facts, "sections", "tension_fall")
        layer("expression_release", {"release_late": True}, fall,
              fall is not None and fall >= 0.3,
              "峰值后回落幅度：大 = 释放充分")

    end = (intent or {}).get("ending") or {}
    if end.get("stagger_voices") is True:
        v = _get(facts, "ending", "stagger_ratio")
        layer("ending", end, v, v is not None and v >= 0.02,
              "各乐器最后结束时间的错落幅度（占曲长）；≥2% 视为不是同时停止")

    t = (intent or {}).get("technique") or {}
    if "density" in t:
        want = str(t["density"])
        v = _get(facts, "performance", "actions_per_note")
        if v is None:
            layer("technique", t, None, False)
        else:
            lo, hi = (0.0, 0.08) if want == "low" else (
                (0.08, 0.25) if want == "medium" else (0.25, 1e9))
            layer("technique", t, v, lo <= v < hi,
                  "奏法/动作密度（次/音）；高低与好坏无关，只看是否符合意图")
    return out


__all__ = ["compare"]
