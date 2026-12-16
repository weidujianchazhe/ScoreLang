# -*- coding: utf-8 -*-
"""S02 规则层权重（**阈值只许出现在这里**）。

死算层（`s02_probe` / `s02_harmony`）不读本文件；只有分段/标签/诊断这些"判断"才用。
权重可整体替换：`load()` 先取内置默认，再用 TOML 覆盖（`tomllib`，标准库）。
"""
from __future__ import annotations

from pathlib import Path

DEFAULTS = {
    "segment": {
        "min_section_bars": 4,      # 一段至少几小节
        "split_ratio": 0.06,        # 切一刀至少要降低多少比例的段内方差（越大越少切）
        "phrase_long_note_bars": 2,  # 长音阈值：时值 ≥ 2 小节的音起句读
        "min_phrase_bars": 2,      # 一短语至少几小节（避免句读碎成一片）
    },
    "label": {
        "density_high": 8.0,       # 每小节音数
        "density_low": 3.0,
        "tension_high": 0.45,      # 纵向张力 0..1
        "tension_low": 0.15,
        "centroid_high": 72,       # MIDI 均值
        "centroid_low": 55,
    },
    "diagnose": {
        "flat_density_range": 1.5,   # 全曲密度极差小于此 → "线条平"
        "high_repeat_ratio": 0.5,    # 重复窗口占比高于此 → "靠重复撑"
        "low_repeat_ratio": 0.05,    # 低于此 → "缺乏呼应"
    },
    "fingering": {
        # 下限按“比普通人稍宽”设；不是绝对物理极限
        "span_limit": 16,            # 同刻跨度提示线（半音）：十度
        "hard_limit": 20,            # 超过此跨度才提示硬约束（八度+五度）
        "jump_limit": 24,            # 相邻手位允许移动（半音；两个八度）
    },
    "perturb": {
        "accent_z": 1.5,             # 力度偏移：至少高出本节均值 1.5 个标准差
        "accent_abs": 200,           # 且绝对值高出 200‰（避免小样本噪声）
        "register_jump": 19,         # 音区突变：比该声部附近中位 ≥ 19 半音（八度+五度）
        "density_slope": 0.5,        # 密度突变：相对上一节变化 ≥ 50%
        "tension_per_event": 0.10,   # L3→L4：每段扰动最多把紧张度抬高多少（按扰动比例饱和）
    },
    "relation": {
        # 关系测量的口径（不是评分阈值）
        "repeat_min_bars": 2,        # 逐音重复至少连续几小节才记一次"复读"
        "layer_gap_limit": 12,       # 相邻音区层间隔超过此值 → 记一处断层
        "pedal_gap_min_beats": 0.1,  # 抬脚到再踩短于此 → 会被链成一个长踏板
    },
    "dim": {
        # 归一化坐标 = sigmoid((原始值 − center) / scale)；坐标是位置，不是分数
        "tension_center": 0.35,      # 纵向+跳进+调外的合成原始值
        "tension_scale": 0.15,
        "drive_center": 6.0,         # 密度（每小节音数）
        "drive_scale": 3.0,
        "space_center": 6.0,         # 留白：密度反向，center 是"中等密度"
        "space_scale": 3.0,
        "bright_center": 64.0,       # 音区重心（MIDI）
        "bright_scale": 10.0,
    },
    "structure": {
        "half_window": 2,
        "history": 4,
        "novelty_weight": 0.6,
        "residual_weight": 0.4,
        "min_distance_bars": 2,
        "peak_z": 0.4,
    },
    "shape": {
        "smoothness_weight": 0.6,
        "curvature_weight": 0.4,
    },
    "energy": {
        "hard_weight": 1.0,
        "shape_weight": 1.0,
        "style_weight": 0.0,
        "preference_weight": 0.0,
    },
}


def _merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load(path=None) -> dict:
    """内置默认 + 可选 TOML 覆盖。"""
    data = {k: dict(v) for k, v in DEFAULTS.items()}
    if path:
        p = Path(path)
        if p.exists():
            try:
                import tomllib
                with p.open("rb") as fh:
                    data = _merge(data, tomllib.load(fh))
            except Exception:
                pass
    return data


def dump_template(path) -> Path:
    """写一份带注释的默认权重文件（给人改）。"""
    p = Path(path)
    lines = ["# S02 规则层权重（阈值只允许出现在这里）", ""]
    for section, kv in DEFAULTS.items():
        lines.append(f"[{section}]")
        for k, v in kv.items():
            lines.append(f"{k} = {v}")
        lines.append("")
    p.write_text("\n".join(lines), encoding="utf-8")
    return p
