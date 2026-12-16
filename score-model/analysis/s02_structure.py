# -*- coding: utf-8 -*-
"""S02 结构信号：自相似、novelty、周期、残差、边界候选。

只做测量与候选，不给“段落语义真值”。
"""
from __future__ import annotations

import math

import numpy as np

import s02_probe
import s02_weights as wt

FEATURE_VERSION = "s02-structure-1"
FEATURE_KEYS = ("density", "vel_mean", "vel_std", "centroid", "span", "poly")


def _bar_units(score) -> int:
    try:
        return max(1, int(score.grid_units_per_quarter) * int(score.time_beats))
    except Exception:
        return 1920


def _matrix(bars):
    x = []
    for b in bars:
        row = []
        for k in FEATURE_KEYS:
            v = b.get(k)
            row.append(0.0 if v is None else float(v))
        x.append(row)
    if not x:
        return np.zeros((0, len(FEATURE_KEYS)))
    x = np.asarray(x, dtype=float)
    med = np.median(x, axis=0)
    scale = np.median(np.abs(x - med), axis=0)
    scale[scale == 0] = x.std(axis=0)[scale == 0]
    scale[scale == 0] = 1.0
    return (x - med) / scale


def _novelty(x: np.ndarray, half: int = 2) -> np.ndarray:
    n = len(x)
    out = np.zeros(n)
    for i in range(1, n):
        left = x[max(0, i - half):i]
        right = x[i:min(n, i + half)]
        if len(left) and len(right):
            out[i] = float(np.linalg.norm(left.mean(0) - right.mean(0)))
    m = out.max()
    return out / m if m > 0 else out


def _residual(x: np.ndarray, history: int = 4) -> np.ndarray:
    n = len(x)
    out = np.zeros(n)
    for i in range(history, n):
        pred = x[i - history:i].mean(0)
        out[i] = float(np.linalg.norm(x[i] - pred))
    m = out.max()
    return out / m if m > 0 else out


def _periodicity(x: np.ndarray) -> dict:
    n = len(x)
    out = {}
    if n < 6:
        return out
    for j, key in enumerate(FEATURE_KEYS):
        s = x[:, j] - x[:, j].mean()
        if not np.any(s):
            continue
        ac = np.correlate(s, s, mode="full")[n - 1:]
        if ac[0] <= 0:
            continue
        ac = ac / ac[0]
        peaks = []
        for lag in range(2, min(32, n // 2) + 1):
            if ac[lag] > 0.15 and ac[lag] >= ac[lag - 1] and ac[lag] >= ac[lag + 1]:
                peaks.append((round(float(ac[lag]), 3), lag))
        peaks.sort(reverse=True)
        if peaks:
            out[key] = [{"period_bars": lag, "strength": v}
                        for v, lag in peaks[:3]]
    # FFT 的粗周期（补充；不替代自相关）
    try:
        for j, key in enumerate(FEATURE_KEYS):
            s = x[:, j] - x[:, j].mean()
            if not np.any(s):
                continue
            spec = np.abs(np.fft.rfft(s))
            spec[0] = 0
            k = int(spec.argmax())
            if k > 0:
                out.setdefault(key, [])
                out[key].append({"fft_period_bars": round(n / k, 2),
                                 "strength": round(float(spec[k] / (spec.max() or 1)), 3)})
    except Exception:
        pass
    return out


def _peaks(score: np.ndarray, *, min_dist: int, z: float = 0.4) -> list:
    n = len(score)
    if n < 3:
        return []
    mu, sd = float(score.mean()), float(score.std())
    th = mu + z * (sd or 0.0)
    cand = []
    for i in range(1, n - 1):
        if score[i] >= score[i - 1] and score[i] >= score[i + 1] and score[i] >= th:
            cand.append((float(score[i]), i))
    cand.sort(reverse=True)
    picked = []
    for s, i in cand:
        if all(abs(i - j) >= min_dist for _, j in picked):
            picked.append((s, i))
    picked.sort(key=lambda x: x[1])
    return picked


def analyze(score, *, probe=None, weights=None) -> dict:
    """SSM 邻域 novelty + 线性残差 + 周期候选 → 边界候选。"""
    cfg = weights if isinstance(weights, dict) else wt.load(weights)
    scfg = cfg.get("structure", {}) or {}
    bars = (probe or s02_probe.analyze(score))["bars"]
    n = len(bars)
    if n < 4:
        return {"bars": n, "feature_keys": list(FEATURE_KEYS),
                "periodicity": {}, "novelty": [], "residual": [],
                "boundaries": [], "note": "too few bars"}

    x = _matrix(bars)
    nov = _novelty(x, half=int(scfg.get("half_window", 2)))
    res = _residual(x, history=int(scfg.get("history", 4)))
    w1 = float(scfg.get("novelty_weight", 0.6))
    w2 = float(scfg.get("residual_weight", 0.4))
    score_line = (w1 * nov + w2 * res)
    if score_line.max() > 0:
        score_line = score_line / score_line.max()

    periods = _periodicity(x)
    min_dist = int(scfg.get("min_distance_bars", 2))
    peaks = _peaks(score_line, min_dist=min_dist, z=float(scfg.get("peak_z", 0.4)))

    boundaries = []
    for s, i in peaks:
        boundaries.append({"bar": i + 1, "score": round(s, 3),
                           "sources": ["novelty", "residual"]})
    # 周期候选：只补“没有邻近候选”的整数周期边界
    best_period = None
    for key, vals in periods.items():
        for v in vals:
            p = int(round(v.get("period_bars") or 0))
            if 2 <= p <= 16:
                best_period = p
                break
        if best_period:
            break
    if best_period:
        for b in range(best_period, n, best_period):
            if all(abs((b + 1) - x["bar"]) >= min_dist for x in boundaries):
                boundaries.append({"bar": b + 1, "score": 0.25,
                                   "sources": ["periodic"]})
        boundaries.sort(key=lambda z: z["bar"])

    return {
        "bars": n,
        "feature_keys": list(FEATURE_KEYS),
        "features": [{k: (b.get(k) if b.get(k) is not None else 0.0)
                      for k in FEATURE_KEYS} for b in bars],
        "novelty": [round(float(v), 3) for v in nov],
        "residual": [round(float(v), 3) for v in res],
        "score": [round(float(v), 3) for v in score_line],
        "periodicity": periods,
        "dominant_period_bars": best_period,
        "boundaries": boundaries[:12],
        "method": "neighborhood novelty + linear residual + autocorrelation/FFT periodicity",
    }


def feature_names() -> list:
    return list(FEATURE_KEYS)
