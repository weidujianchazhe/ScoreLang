# -*- coding: utf-8 -*-
"""偏好数据契约与损失；只定义，不训练。"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class PreferencePair:
    key_a: str
    key_b: str
    category: str
    preferred: str          # "a" / "b"
    source: str = "human"
    confidence: float = 1.0


def bt_loss(score_a, score_b, *, prefer_a=True) -> float:
    """Bradley-Terry 的负 log 似然；分数越高越好。"""
    a = np.asarray(score_a, dtype=np.float64)
    b = np.asarray(score_b, dtype=np.float64)
    diff = a - b if prefer_a else b - a
    return float(np.mean(np.log1p(np.exp(-diff))))


def preference_accuracy(score_a, score_b, preferred) -> float:
    a = np.asarray(score_a, dtype=np.float64)
    b = np.asarray(score_b, dtype=np.float64)
    pref = np.asarray(preferred)
    if len(a) != len(b) or len(a) != len(pref):
        raise ValueError("长度不一致")
    pred = np.where(a >= b, "a", "b")
    return float(np.mean(pred == pref))
