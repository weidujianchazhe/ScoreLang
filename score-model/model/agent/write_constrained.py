# -*- coding: utf-8 -*-
"""生成 → 时间重排 → 目标时长渲染。"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "model", ROOT / "model" / "pipeline",
           ROOT / "model" / "incremental", ROOT / "analysis",
           ROOT / "score", ROOT / "score" / "ms",
           ROOT / "score" / "ms" / "_core", ROOT / "score" / "perform"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import agent.render as render
import tokenizer
from agent.a import build_a
from agent.b import build_b
from agent.constrained import retime_score
from agent.spec import MusicSpec


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--agent", choices=["A", "B"], required=True)
    ap.add_argument("--target-seconds", type=float, required=True)
    ap.add_argument("--max-new", type=int, default=800)
    ap.add_argument("--out", required=True)
    ap.add_argument("--bpm", type=float, default=90)
    args = ap.parse_args(argv)
    spec = MusicSpec(bars=max(2, int(args.target_seconds / 2)),
                     seconds=args.target_seconds,
                     styles={"classical": 1.0} if args.agent == "A" else {"modern": 1.0},
                     instruments=["piano"], bpm=args.bpm)
    agent = (build_a if args.agent == "A" else build_b)(with_generator=True)
    toks = agent.write(spec, max_new_tokens=args.max_new, temperature=0.85,
                       top_k=12, stop_on_eos=False)
    score = tokenizer.to_score(toks)
    score = retime_score(score, args.target_seconds)
    toks2 = tokenizer.tokenize(score, include_ids=False)
    out = Path(args.out)
    files = render.write_delivery(toks2, out, args.agent, bpm=args.bpm, render=True)
    end = max((n.onset + n.duration for n in score.notes), default=0)
    report = {"agent": args.agent, "tokens": len(toks), "notes": len(score.notes),
              "target_seconds": args.target_seconds,
              "actual_seconds": round(end * 500_000 / max(1, score.grid_units_per_quarter) / 1e6, 1),
              "files": files}
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1),
                                     encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
