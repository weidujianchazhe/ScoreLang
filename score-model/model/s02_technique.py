# -*- coding: utf-8 -*-
"""S02 局部技法特征：键位/时间/触键/复调关系（确定性、可复算）。"""
from __future__ import annotations

import numpy as np

FEATURE_VERSION = "s02-technique-local-1"
FEATURE_NAMES = (
    "note_count", "duration_s", "density",
    "register_min", "register_max", "register_mean", "register_span",
    "interval_mean_abs", "interval_signed_mean", "interval_cv",
    "stepwise_rate", "leap_rate", "repeated_rate",
    "direction_change_rate", "contour_slope", "contour_curvature",
    "polyphony_mean", "chord_rate", "arpeggio_rate",
    "onset_gap_mean", "onset_gap_cv", "duration_cv",
    "velocity_mean", "velocity_std", "pedal_rate",
)


def _semis(notes):
    out = []
    for n in notes:
        p = getattr(n, "pitch", None)
        out.append(int(getattr(p, "semitone", 0) or 0))
    return out


def build(score):
    notes = sorted(list(getattr(score, "notes", []) or []),
                   key=lambda n: (int(getattr(n, "onset", 0)), int(getattr(getattr(n, "pitch", None), "semitone", 0))))
    n = len(notes)
    if n == 0:
        return np.zeros(len(FEATURE_NAMES), dtype=np.float32)
    guq = max(1, int(getattr(score, "grid_units_per_quarter", 480) or 480))
    end = max(int(getattr(x, "onset", 0)) + int(getattr(x, "duration", 0)) for x in notes)
    sec = end * 500_000 / guq / 1_000_000.0
    ps = _semis(notes)
    onsets = [int(getattr(x, "onset", 0)) for x in notes]
    groups = {}
    for x in notes:
        groups.setdefault(int(getattr(x, "onset", 0)), []).append(x)
    ps_un = sorted(ps)
    intervals = [b - a for a, b in zip(ps, ps[1:])]
    abs_i = [abs(x) for x in intervals]
    signs = [1 if x > 0 else (-1 if x < 0 else 0) for x in intervals]
    nz = [x for x in signs if x]
    changes = sum(1 for a, b in zip(nz, nz[1:]) if a != b)
    gaps = [b - a for a, b in zip(onsets, onsets[1:]) if b >= a]
    mean_gap = float(np.mean(gaps)) if gaps else 0.0
    gap_cv = float(np.std(gaps) / (mean_gap + 1e-9)) if gaps else 0.0
    dur = np.asarray([int(getattr(x, "duration", 0)) for x in notes], dtype=float)
    vel = np.asarray([int(getattr(x, "dynamics_permille", 0) or 0) for x in notes], dtype=float)
    vel = vel[vel > 0]
    mean_i = float(np.mean(intervals)) if intervals else 0.0
    std_i = float(np.std(intervals)) if intervals else 0.0
    # 音高序列的线性斜率/二阶差分，作为轮廓局部关系
    x = np.arange(n, dtype=float)
    slope = float(np.polyfit(x, np.asarray(ps, dtype=float), 1)[0]) if n >= 2 else 0.0
    curv = float(np.mean(np.abs(np.diff(np.diff(np.asarray(ps, dtype=float)))))) if n >= 3 else 0.0
    vals = [
        n, sec, n / max(sec, 1e-6),
        min(ps_un), max(ps_un), float(np.mean(ps_un)), max(ps_un) - min(ps_un),
        float(np.mean(abs_i)) if abs_i else 0.0, mean_i, std_i,
        sum(1 for x in abs_i if 0 < x <= 2) / max(1, len(abs_i)),
        sum(1 for x in abs_i if x >= 7) / max(1, len(abs_i)),
        sum(1 for x in abs_i if x == 0) / max(1, len(abs_i)),
        changes / max(1, len(nz)), slope, curv,
        n / max(1, len(groups)), sum(1 for g in groups.values() if len(g) > 1) / max(1, len(groups)),
        sum(1 for x in abs_i if 3 <= x <= 12) / max(1, len(abs_i)),
        mean_gap, gap_cv, float(np.std(dur) / (np.mean(dur) + 1e-9)),
        float(np.mean(vel)) if len(vel) else 0.0, float(np.std(vel)) if len(vel) else 0.0,
        len(getattr(score, "pedal_marks", []) or []) / max(1, len(groups)),
    ]
    return np.asarray(vals, dtype=np.float32)


def as_dict(score):
    return dict(zip(FEATURE_NAMES, build(score).tolist()))
