# -*- coding: utf-8 -*-
"""S02 辅助目标：把确定性测量整理成 B/C 可学习的 target 向量。"""
from __future__ import annotations

import numpy as np

import s02_api

TARGET_VERSION = "s02-aux-1"
TARGET_NAMES = (
    "density_mean", "centroid_mean", "span_mean",
    "contour_smoothness", "contour_curvature",
    "chord_rate", "arpeggio_rate", "scale_rate", "solo_ratio",
    "bars", "boundary_count", "dominant_period_bars",
    "novelty_max", "novelty_mean", "residual_max", "residual_mean",
)


def build_targets(score) -> np.ndarray:
    p = s02_api.build_payload(score)
    f = (p.get("shape") or {}).get("features") or {}
    st = p.get("structure") or {}
    tech = p.get("technique") or {}
    nov = st.get("novelty") or [0.0]
    res = st.get("residual") or [0.0]
    vals = [
        f.get("density_mean", 0.0), f.get("centroid_mean", 0.0),
        f.get("span_mean", 0.0), f.get("contour_smoothness", 0.0),
        f.get("contour_curvature", 0.0), tech.get("chord_rate", 0.0),
        tech.get("arpeggio_rate", 0.0), tech.get("scale_rate", 0.0),
        tech.get("solo_ratio", 0.0), st.get("bars", 0.0),
        len(st.get("boundaries") or []), st.get("dominant_period_bars") or 0.0,
        max(nov), sum(nov) / max(1, len(nov)),
        max(res), sum(res) / max(1, len(res)),
    ]
    return np.asarray(vals, dtype=np.float32)


def as_dict(score) -> dict:
    return dict(zip(TARGET_NAMES, build_targets(score).tolist()))
