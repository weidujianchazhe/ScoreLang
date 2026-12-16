# -*- coding: utf-8 -*-
"""训练 S02 adapter：MS 分数 → S02 target → 低维 embedding。"""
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
import s02_targets
import weights
from s02_head import S02Adapter
sys.path.insert(0, str(ROOT / "model"))
from schema.versions import S02_ADAPTER_VERSION, S02_AUX_VERSION


def load_targets(path):
    p = Path(path)
    if p.suffix == ".md":
        doc = ms_md.load(p)
        score, _ = ms_to_s02.to_s02(doc, time_base_us=500_000)
    else:
        import s02_io
        score = s02_io.parse(p.read_text(encoding="utf-8"))
    return s02_targets.build_targets(score)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("scores", nargs="*")
    ap.add_argument("--manifest", default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--dim", type=int, default=32)
    args = ap.parse_args(argv)
    scores = list(args.scores)
    if args.manifest:
        split = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
        scores += list(split.get("train", [])) + list(split.get("valid", [])) + list(split.get("test", []))
    if not scores:
        raise SystemExit("没有输入乐谱")
    X = np.vstack([load_targets(p) for p in scores])
    ad = S02Adapter(X.shape[1], args.dim).fit(X)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    weights.save_weights(out / "s02_adapter.safetensors", ad.state_dict(), {
        "model_type": "s02_adapter",
        "input_dim": int(X.shape[1]),
        "out_dim": int(args.dim),
        "s02_aux_version": S02_AUX_VERSION,
        "s02_adapter_version": S02_ADAPTER_VERSION,
        "samples": int(len(X)),
    })
    print(json.dumps({"samples": len(X), "input_dim": X.shape[1],
                      "out_dim": args.dim}, ensure_ascii=False))


if __name__ == "__main__":
    main()
