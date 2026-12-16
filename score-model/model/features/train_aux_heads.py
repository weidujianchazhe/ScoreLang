# -*- coding: utf-8 -*-
"""训练 C/辅助头：feature_vector → S02 targets 或辅助标签。"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "model", ROOT / "model" / "pipeline",
           ROOT / "analysis"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import numpy as np
import weights
from s02_head import S02AuxHead
from schema.versions import S02_AUX_VERSION


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, help="JSONL: features + targets")
    ap.add_argument("--out", required=True)
    ap.add_argument("--alpha", type=float, default=1.0)
    args = ap.parse_args(argv)
    X, Y = [], []
    for line in Path(args.data).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        X.append(row["features"])
        Y.append(row["targets"])
    X = np.asarray(X, dtype=np.float32)
    Y = np.asarray(Y, dtype=np.float32)
    head = S02AuxHead(X.shape[1], Y.shape[1], alpha=args.alpha).fit(X, Y)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    weights.save_weights(out / "aux_head.safetensors", head.state_dict(), {
        "model_type": "s02_aux_head",
        "input_dim": int(X.shape[1]),
        "target_dim": int(Y.shape[1]),
        "samples": int(len(X)),
        "s02_aux_version": S02_AUX_VERSION,
    })
    pred = head.predict(X)
    print(json.dumps({"samples": len(X), "mse": float(np.mean((pred - Y) ** 2))},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
