# -*- coding: utf-8 -*-
"""S02 基础特征向量：固定名称与顺序，供学习权重使用。

只做“名称/顺序/展平”，不做评分。模型训练必须按 `FEATURE_NAMES`
读取；新增特征必须升 `FEATURE_VERSION`。
"""
from __future__ import annotations

FEATURE_VERSION = "s02-foundation-1"

SHAPE_NAMES = (
    "density_mean", "density_cv", "centroid_mean", "centroid_std",
    "span_mean", "contour_smoothness", "contour_curvature",
    "arc_peak_position", "arc_rise", "arc_fall",
    "chord_rate", "arpeggio_rate", "scale_rate", "solo_ratio",
    "technique_density",
)
TECH_NAMES = (
    "chords", "chord_max", "dyads", "arpeggios", "scale_runs",
    "repeated_notes", "large_leaps", "solo_bars", "solo_ratio",
    "hand_crossings", "actions", "articulations", "technique_density",
)
STRUCT_NAMES = (
    "bars", "boundary_count", "dominant_period_bars",
    "novelty_max", "residual_max",
)

FEATURE_NAMES = SHAPE_NAMES + TECH_NAMES + STRUCT_NAMES


def vector(payload: dict) -> list[float]:
    """从 s02_api.build_payload 的输出取固定顺序向量。"""
    shape = (payload.get("shape") or {}).get("features") or {}
    tech = payload.get("technique") or {}
    st = payload.get("structure") or {}
    nov = st.get("novelty") or []
    res = st.get("residual") or []
    vals = []
    for k in SHAPE_NAMES:
        vals.append(float(shape.get(k) or 0.0))
    for k in TECH_NAMES:
        vals.append(float(tech.get(k) or 0.0))
    vals.extend([
        float(st.get("bars") or 0.0),
        float(len(st.get("boundaries") or [])),
        float(st.get("dominant_period_bars") or 0.0),
        float(max(nov) if nov else 0.0),
        float(max(res) if res else 0.0),
    ])
    return vals


def names() -> list[str]:
    return list(FEATURE_NAMES)
