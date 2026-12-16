# -*- coding: utf-8 -*-
"""S02 形状/能量基底：曲线的平滑、曲率、弧线；不输出“好听分”。

energy 只给可计算的项：
  hard       约束违反（由调用方传入；未传入则 None）
  shape      形状不规则度（低=平滑，高=陡/碎）
  style      风格距离（预留，当前 None）
  preference 人类偏好（预留，当前 None）
"""
from __future__ import annotations

import math

import s02_probe
import s02_weights as wt

FEATURE_VERSION = "s02-shape-1"
FEATURE_NAMES = (
    "density_mean", "density_cv", "centroid_mean", "centroid_std",
    "span_mean", "contour_smoothness", "contour_curvature",
    "arc_peak_position", "arc_rise", "arc_fall",
    "chord_rate", "arpeggio_rate", "scale_rate", "solo_ratio",
    "technique_density",
)


def _series(bars, key):
    out = []
    for b in bars:
        v = b.get(key)
        out.append(float(v) if v is not None else 0.0)
    return out


def _mean(x):
    return sum(x) / len(x) if x else 0.0


def _std(x):
    if len(x) < 2:
        return 0.0
    m = _mean(x)
    return math.sqrt(sum((v - m) ** 2 for v in x) / len(x))


def _curve_shape(vals):
    if len(vals) < 3:
        return {"smoothness": 1.0, "curvature": 0.0,
                "peak_position": 0.5, "rise": 0.0, "fall": 0.0}
    lo, hi = min(vals), max(vals)
    rng = hi - lo
    if rng <= 0:
        return {"smoothness": 1.0, "curvature": 0.0,
                "peak_position": 0.5, "rise": 0.0, "fall": 0.0}
    tv = sum(abs(b - a) for a, b in zip(vals, vals[1:])) / rng
    curv = sum(abs(c - 2 * b + a) for a, b, c in zip(vals, vals[1:], vals[2:]))
    curv = curv / (rng * max(1, len(vals) - 2))
    peak = vals.index(hi) / max(1, len(vals) - 1)
    return {
        "smoothness": round(max(0.0, 1.0 - min(1.0, tv / max(1, len(vals) - 1))), 3),
        "curvature": round(min(1.0, curv), 3),
        "peak_position": round(peak, 3),
        "rise": round((hi - vals[0]) / rng, 3),
        "fall": round((hi - vals[-1]) / rng, 3),
    }


def analyze(score, *, probe=None, structure=None, technique=None,
            violations=None, weights=None) -> dict:
    cfg = weights if isinstance(weights, dict) else wt.load(weights)
    shcfg = cfg.get("shape", {}) or {}
    pr = probe or s02_probe.analyze(score)
    bars = pr.get("bars") or []
    dens = _series(bars, "density")
    cent = _series(bars, "centroid")
    vel = _series(bars, "vel_mean")
    spans = _series(bars, "span")

    dshape = _curve_shape(dens)
    cshape = _curve_shape(cent)
    vshape = _curve_shape(vel)

    tech = technique or {}
    shape = {
        "density_mean": round(_mean(dens), 3),
        "density_cv": round((_std(dens) / _mean(dens)) if _mean(dens) else 0.0, 3),
        "centroid_mean": round(_mean(cent), 3),
        "centroid_std": round(_std(cent), 3),
        "span_mean": round(_mean(spans), 3),
        "contour_smoothness": round((dshape["smoothness"] + cshape["smoothness"]
                                     + vshape["smoothness"]) / 3, 3),
        "contour_curvature": round((dshape["curvature"] + cshape["curvature"]
                                    + vshape["curvature"]) / 3, 3),
        "arc_peak_position": round((dshape["peak_position"] + cshape["peak_position"]
                                    + vshape["peak_position"]) / 3, 3),
        "arc_rise": round((dshape["rise"] + cshape["rise"] + vshape["rise"]) / 3, 3),
        "arc_fall": round((dshape["fall"] + cshape["fall"] + vshape["fall"]) / 3, 3),
        "chord_rate": round(float(tech.get("chord_rate") or 0), 3),
        "arpeggio_rate": round(float(tech.get("arpeggio_rate") or 0), 3),
        "scale_rate": round(float(tech.get("scale_rate") or 0), 3),
        "solo_ratio": round(float(tech.get("solo_ratio") or 0), 3),
        "technique_density": round(float(tech.get("technique_density") or 0), 4),
    }

    # 形状不规则度：平滑的反面 + 曲率；只给分量，不给“美学总分”
    w_s = float(shcfg.get("smoothness_weight", 0.6))
    w_c = float(shcfg.get("curvature_weight", 0.4))
    irregularity = w_s * (1.0 - shape["contour_smoothness"]) + w_c * shape["contour_curvature"]
    energy = {
        "hard": None if violations is None else {
            "count": len(violations),
            "codes": sorted({v.get("code") for v in violations if isinstance(v, dict)}),
        },
        "shape": {
            "irregularity": round(irregularity, 3),
            "smoothness": shape["contour_smoothness"],
            "curvature": shape["contour_curvature"],
            "arc_peak_position": shape["arc_peak_position"],
        },
        "style": None,
        "preference": None,
        "note": "style/preference 未训练；当前只有可计算形状项",
    }

    return {
        "feature_version": FEATURE_VERSION,
        "features": shape,
        "curves": {"density": dshape, "centroid": cshape, "velocity": vshape},
        "energy": energy,
        "structure_boundaries": (structure or {}).get("boundaries", []),
    }


def feature_names() -> list:
    return list(FEATURE_NAMES)
