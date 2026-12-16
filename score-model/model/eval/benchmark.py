# -*- coding: utf-8 -*-
"""固定评估基准：按作品切分 + 指标。"""
from __future__ import annotations

import json
from pathlib import Path

from features.dataset import load_labeled, split_rows
import metrics


def build_manifest(library, out_path, *, seed=0) -> dict:
    rows = load_labeled(library)
    sp = split_rows(rows, seed=seed)
    manifest = {
        "seed": seed,
        "n": len(rows),
        "split": {k: [r["key"] for r in v] for k, v in sp.items()},
        "feature_version": rows[0]["feature_names"] if rows else [],
    }
    Path(out_path).write_text(json.dumps(manifest, ensure_ascii=False, indent=1),
                              encoding="utf-8")
    return manifest


def evaluate(rows, predictor) -> dict:
    by = {}
    for r in rows:
        y = r["y"]
        p = float(predictor(r["x"]))
        by.setdefault(r.get("category", "all"), []).append((y, p))
    out = {}
    for k, vals in by.items():
        ys = [v[0] for v in vals]
        ps = [v[1] for v in vals]
        out[k] = {"n": len(vals), "mae": metrics.mae(ys, ps),
                   "spearman": metrics.spearman(ys, ps)}
    return out
