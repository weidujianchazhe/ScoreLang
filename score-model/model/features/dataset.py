# -*- coding: utf-8 -*-
"""C 阶段数据：从 library/dataset.jsonl + .s02 取 feature_vector 和标签。"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
for _p in (_ROOT, _ROOT / "analysis", _ROOT / "model",
           _ROOT / "score", _ROOT / "score" / "ms",
           _ROOT / "score" / "ms" / "_core"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import s02_api


def _bucket(key, seed=0):
    h = hashlib.sha256(f"{seed}:{key}".encode()).hexdigest()
    return int(h[:12], 16) / float(16 ** 12)


def load_labeled(library, *, target="quality.overall"):
    root = Path(library)
    ds = root / "dataset.jsonl"
    rows = []
    for line in ds.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        d = json.loads(line)
        q = (d.get("quality") or {})
        y = (q.get("overall") if target == "quality.overall" else q.get(target))
        if y is None:
            continue
        rid = d.get("run_id")
        p = root / "runs" / rid / "piece.s02"
        if not p.exists():
            continue
        payload = s02_api.payload(p)
        rows.append({
            "key": rid,
            "x": payload["feature_vector"],
            "y": float(y),
            "feature_names": payload["feature_schema"]["foundation"],
        })
    return rows


def split_rows(rows, *, ratios=(0.7, 0.15, 0.15), seed=0):
    out = {"train": [], "valid": [], "test": []}
    for r in rows:
        b = _bucket(r["key"], seed)
        if b < ratios[0]:
            out["train"].append(r)
        elif b < ratios[0] + ratios[1]:
            out["valid"].append(r)
        else:
            out["test"].append(r)
    return out
