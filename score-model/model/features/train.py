# -*- coding: utf-8 -*-
"""C 阶段训练入口：Ridge 基线。"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

_ROOT = Path(__file__).resolve().parents[2]
for _p in (_ROOT, _ROOT / "model", _ROOT / "model" / "pipeline"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from .dataset import load_labeled, split_rows
from .model import RidgeModel
import metrics
import weights


def train(library, out_dir, *, alpha=1.0, seed=0):
    rows = load_labeled(library)
    if len(rows) < 3:
        raise ValueError(f"有效标签太少：{len(rows)}")
    sp = split_rows(rows, seed=seed)
    if not sp["train"]:
        raise ValueError("train 为空")
    X = np.asarray([r["x"] for r in sp["train"]], dtype=np.float64)
    y = np.asarray([r["y"] for r in sp["train"]], dtype=np.float64)
    model = RidgeModel(alpha=alpha).fit(X, y)

    def ev(rows_):
        if not rows_:
            return {"n": 0, "mae": None, "spearman": None}
        yy = np.asarray([r["y"] for r in rows_], dtype=np.float64)
        pp = model.predict(np.asarray([r["x"] for r in rows_], dtype=np.float64))
        return {"n": len(rows_), "mae": metrics.mae(yy, pp),
                "spearman": metrics.spearman(yy, pp)}

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    weights.save_weights(out / "perf_model.safetensors", model.state_dict(), {
        "model_type": "feature_ridge",
        "target": "quality.overall",
        "feature_version": "s02-foundation-1",
        "n_features": int(len(model.coef)),
        "n_train": len(sp["train"]),
        "alpha": float(alpha),
    })
    report = {
        "n": len(rows),
        "split": {k: len(v) for k, v in sp.items()},
        "train": ev(sp["train"]), "valid": ev(sp["valid"]), "test": ev(sp["test"]),
        "weights": str(out / "perf_model.safetensors"),
    }
    (out / "train_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1),
                                           encoding="utf-8")
    return report


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--library", default=None, help="library 目录（含 dataset.jsonl）")
    ap.add_argument("--out", default="model/weights/feature_v001")
    ap.add_argument("--alpha", type=float, default=1.0)
    args = ap.parse_args(argv)
    if not args.library:
        raise SystemExit("需要 --library")
    print(train(args.library, args.out, alpha=args.alpha))


if __name__ == "__main__":
    main()
