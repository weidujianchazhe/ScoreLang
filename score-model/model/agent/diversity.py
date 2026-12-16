# -*- coding: utf-8 -*-
"""双 Agent 多样性/塌缩监控。"""
from __future__ import annotations

import numpy as np


def score_correlation(a, b) -> float | None:
    a = np.asarray(a, dtype=np.float64)
    b = np.asarray(b, dtype=np.float64)
    if len(a) < 3 or np.std(a) == 0 or np.std(b) == 0:
        return None
    return float(np.corrcoef(a, b)[0, 1])


def disagreement_rate(a, b, *, tolerance=0.05) -> float:
    a = np.asarray(a, dtype=np.float64)
    b = np.asarray(b, dtype=np.float64)
    if not len(a):
        return 0.0
    return float(np.mean(np.abs(a - b) > tolerance))


def collapse(a, b, *, corr_high=0.98, disagree_low=0.01) -> dict:
    corr = score_correlation(a, b)
    dis = disagreement_rate(a, b)
    reasons = []
    if corr is not None and abs(corr) >= corr_high:
        reasons.append("评分相关性过高，疑似塌缩")
    if dis <= disagree_low:
        reasons.append("分歧率过低，互学价值下降")
    return {"collapsed": bool(reasons), "correlation": corr,
            "disagreement": dis, "reasons": reasons}
