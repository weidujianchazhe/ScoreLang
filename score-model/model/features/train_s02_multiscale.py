# -*- coding: utf-8 -*-
"""S02 多尺度辅助头：C 特征 → 多尺度 S02 targets。"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "model", ROOT / "model" / "pipeline",
           ROOT / "analysis", ROOT / "score", ROOT / "score" / "ms",
           ROOT / "score" / "ms" / "_core", ROOT / "score" / "perform"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import numpy as np
import ms_md
import ms_to_s02
import s02_api
import s02_features
import s02_multiscale
import weights
from s02_head import S02AuxHead
sys.path.insert(0, str(ROOT / "model"))
from schema.versions import S02_AUX_VERSION


def load_score(path):
    p = Path(path)
    if p.suffix == ".md":
        doc = ms_md.load(p)
        score, _ = ms_to_s02.to_s02(doc, time_base_us=500_000)
    else:
        import s02_io
        score = s02_io.parse(p.read_text(encoding="utf-8"))
    return score


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--alpha", type=float, default=1.0)
    args = ap.parse_args(argv)
    split = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    train_paths = list(split.get("train", []))
    valid_paths = list(split.get("valid", []))
    X, Y, VX, VY = [], [], [], []
    for path in train_paths:
        score = load_score(path)
        payload = s02_api.build_payload(score)
        f = (payload.get("shape") or {}).get("features") or {}
        X.append([float(f.get(k, 0.0)) for k in s02_features.FEATURE_NAMES])
        Y.append(s02_multiscale.build_scale_targets(score))
    for path in valid_paths:
        score = load_score(path)
        payload = s02_api.build_payload(score)
        f = (payload.get("shape") or {}).get("features") or {}
        VX.append([float(f.get(k, 0.0)) for k in s02_features.FEATURE_NAMES])
        VY.append(s02_multiscale.build_scale_targets(score))
    X = np.asarray(X, dtype=np.float32)
    Y = np.asarray(Y, dtype=np.float32)
    head = S02AuxHead(X.shape[1], Y.shape[1], alpha=args.alpha).fit(X, Y)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    metrics = {"train_samples": int(len(X)), "valid_samples": int(len(VX)),
               "mse": float(np.mean((head.predict(X) - Y) ** 2))}
    if VX:
        P = np.asarray(VX, dtype=np.float32)
        T = np.asarray(VY, dtype=np.float32)
        pred = head.predict(P)
        raw = np.mean((pred - T) ** 2)
        denom = np.sum((T - T.mean(0, keepdims=True)) ** 2)
        r2 = 1.0 - np.sum((pred - T) ** 2) / denom if denom else 0.0
        metrics.update({"valid_mse": float(raw),
                        "valid_nrmse": float(np.sqrt(raw) / (np.std(T) + 1e-9)),
                        "valid_r2": float(r2)})
    weights.save_weights(out / "aux_multiscale.safetensors", head.state_dict(), {
        "model_type": "s02_multiscale_head",
        "input_dim": int(X.shape[1]),
        "target_dim": int(Y.shape[1]),
        "samples": int(len(X)),
        "s02_aux_version": S02_AUX_VERSION,
        "s02_multiscale_version": s02_multiscale.MULTISCALE_VERSION,
        "feature_version": s02_features.FEATURE_VERSION,
        **metrics,
    })
    print(json.dumps(metrics, ensure_ascii=False))


if __name__ == "__main__":
    main()
