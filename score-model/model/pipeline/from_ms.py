# -*- coding: utf-8 -*-
"""MS 1.0 → Record；训练/增量入口。"""
from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
for _p in (_ROOT, _ROOT / "model", _ROOT / "analysis",
           _ROOT / "score", _ROOT / "score" / "ms",
           _ROOT / "score" / "ms" / "_core", _ROOT / "score" / "perform"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import ms_md
import ms_to_s02
import s02_api
from records import Record


def record_from_ms(path, *, category="style:unknown", target=None,
                   good=True, source="human", confidence=1.0) -> Record:
    p = Path(path)
    doc = ms_md.load(p)
    score, _gaps = ms_to_s02.to_s02(doc, time_base_us=500_000)
    payload = s02_api.build_payload(score)
    return Record(
        key=p.stem, category=category,
        features=payload["feature_vector"], target=target,
        good=good, source=source, confidence=confidence)


def records_from_ms(paths, **kwargs):
    return [record_from_ms(p, **kwargs) for p in paths]
