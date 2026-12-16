# -*- coding: utf-8 -*-
"""约束输出：保留生成音符序列，重排成目标时长的连续时间轴。"""
from __future__ import annotations

from dataclasses import replace


def retime_score(score, target_seconds: float, *, time_base_us=500_000):
    """按音符顺序分配 onset/duration，避免全堆在 0 秒。"""
    if not score.notes:
        return score
    guq = int(getattr(score, "grid_units_per_quarter", 480))
    n = len(score.notes)
    step = target_seconds * 1_000_000.0 * guq / time_base_us / max(1, n)
    dur = max(1, int(round(step * 0.82)))
    for i, note in enumerate(score.notes):
        note.onset = int(round(i * step))
        note.duration = dur
        note.measure = note.onset // max(1, guq * int(getattr(score, "time_beats", 4)))
    score.notes = [n for n in score.notes if n.onset < target_seconds * 1_000_000.0 * guq / time_base_us]
    return score
