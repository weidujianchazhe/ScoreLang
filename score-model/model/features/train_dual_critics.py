# -*- coding: utf-8 -*-
"""训练两个不同视角的 critic：A 结构/技巧，B 结构/织体。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "model", ROOT / "model" / "pipeline",
           ROOT / "analysis", ROOT / "score", ROOT / "score" / "ms",
           ROOT / "score" / "ms" / "_core", ROOT / "score" / "perform"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from features.dataset import load_labeled, split_rows
from features.model import RidgeModel
import weights

A_VIEW = list(range(0, 28)) + [15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27]
B_VIEW = [2, 3, 6, 7, 8, 9, 20, 21, 22, 23, 24, 25, 28, 29, 30, 31, 32]


def fit_view(rows, indices, *, alpha):
    X = np.asarray([r["x"] for r in rows], dtype=np.float64)
    y = np.asarray([r["y"] for r in rows], dtype=np.float64)
    idx = sorted(set(indices))
    m = RidgeModel(alpha=alpha).fit(X[:, idx], y)
    full_coef = np.zeros(X.shape[1], dtype=np.float32)
    full_coef[idx] = m.coef
    full_mean = np.zeros(X.shape[1], dtype=np.float64)
    full_std = np.ones(X.shape[1], dtype=np.float64)
    full_mean[idx] = m.mean
    full_std[idx] = m.std
    m.coef = full_coef
    m.mean = full_mean
    m.std = full_std
    return m, idx


def main():
    library = ROOT.parent / "library"
    rows = load_labeled(library)
    sp = split_rows(rows)
    print("labels", len(rows), "train", len(sp["train"]))
    out = ROOT / "model" / "agents"
    for key, indices, alpha in (("A", A_VIEW, 1.0), ("B", B_VIEW, 4.0)):
        m, idx = fit_view(sp["train"], indices, alpha=alpha)
        p = out / key / "weights" / "critic.safetensors"
        weights.save_weights(p, m.state_dict(), {
            "model_type": "feature_ridge",
            "target": "quality.overall",
            "view": key,
            "indices": idx,
            "alpha": alpha,
            "n_features": len(idx),
            "n_train": len(sp["train"]),
        })
        state = json.loads((out / key / "state.json").read_text(encoding="utf-8"))
        state["critic"] = "weights/critic.safetensors"
        state["critic_view"] = key
        (out / key / "state.json").write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
        print(key, "critic", p, "features", len(idx))


if __name__ == "__main__":
    main()
