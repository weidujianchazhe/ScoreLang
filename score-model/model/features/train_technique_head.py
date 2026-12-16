# -*- coding: utf-8 -*-
"""训练技法多标签头（S02 local features → technique labels）。"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

LIB = Path(__file__).resolve().parents[3] / "library"
MODEL = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(LIB.parent / "score-model"), str(LIB.parent / "score-model" / "model"),
                str(LIB.parent / "score-model" / "model" / "lm"),
                str(LIB.parent / "score-model" / "analysis"),
                str(LIB.parent / "score-model" / "score"),
                str(LIB.parent / "score-model" / "score" / "ms"),
                str(LIB.parent / "score-model" / "score" / "ms" / "_core"),
                str(LIB.parent / "score-model" / "score" / "perform")]
import numpy as np
import ms_md
import ms_to_s02
import s02_technique
import weights
from technique_head import TechniqueHead


def load_score(path):
    doc = ms_md.load(path)
    score, _ = ms_to_s02.to_s02(doc, time_base_us=500_000)
    return score


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default=str(LIB / "datasets_technique"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--alpha", type=float, default=1.0)
    args = ap.parse_args(argv)
    d = Path(args.dataset)
    manifest = [json.loads(l) for l in (d / "manifest.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    labels = sorted({t for r in manifest for t in (r.get("techniques") or [])})
    X, Y = [], []
    for r in manifest:
        score = load_score(LIB / r["ms_path"])
        X.append(s02_technique.build(score))
        Y.append([1.0 if t in (r.get("techniques") or []) else 0.0 for t in labels])
    X = np.asarray(X, dtype=np.float32)
    Y = np.asarray(Y, dtype=np.float32)
    head = TechniqueHead(X.shape[1], labels, alpha=args.alpha).fit(X, Y)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    weights.save_weights(out / "technique_head.safetensors", head.state_dict(), {
        "model_type": "technique_head",
        "input_dim": int(X.shape[1]),
        "labels": labels,
        "samples": int(len(X)),
        "feature_version": s02_technique.FEATURE_VERSION,
    })
    scores = head.predict_scores(X)
    print(json.dumps({"samples": len(X), "labels": labels,
                      "mse": float(np.mean((scores - Y) ** 2))}, ensure_ascii=False))


if __name__ == "__main__":
    main()
