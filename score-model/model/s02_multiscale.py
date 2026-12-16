# -*- coding: utf-8 -*-
"""S02 多尺度目标：phrase/section/movement/work 的聚合。"""
from __future__ import annotations

import copy
import numpy as np

import s02_targets

MULTISCALE_VERSION = "s02-multiscale-1"
SCALES = ("phrase", "section", "movement", "work")


def _bar_units(score):
    return max(1, int(score.grid_units_per_quarter) * int(getattr(score, "time_beats", 4)))


def _segment_targets(score, bar_size):
    bar = _bar_units(score)
    total = max(1, max((n.onset + n.duration for n in score.notes), default=0) // bar + 1)
    out = []
    for start in range(0, total, max(1, bar_size)):
        notes = [n for n in score.notes if start * bar <= n.onset < (start + bar_size) * bar]
        if not notes:
            continue
        sub = copy.copy(score)
        sub.notes = notes
        out.append(s02_targets.build_targets(sub))
    return out


def build_scale_targets(score, *, phrase_bars=2, section_bars=8, movement_bars=32):
    """每个尺度：均值 + 最大值，拼成固定向量。"""
    chunks = {
        "phrase": _segment_targets(score, phrase_bars),
        "section": _segment_targets(score, section_bars),
        "movement": _segment_targets(score, movement_bars),
        "work": [s02_targets.build_targets(score)],
    }
    out = []
    for scale in SCALES:
        vals = np.asarray(chunks[scale], dtype=np.float32)
        if len(vals) == 0:
            vals = np.zeros((1, len(s02_targets.TARGET_NAMES)), dtype=np.float32)
        out.extend([vals.mean(0), vals.max(0)])
    return np.concatenate(out).astype(np.float32)


def names():
    out = []
    for scale in SCALES:
        out += [f"{scale}:{n}:mean" for n in s02_targets.TARGET_NAMES]
        out += [f"{scale}:{n}:max" for n in s02_targets.TARGET_NAMES]
    return out
