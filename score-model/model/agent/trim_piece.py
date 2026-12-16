# -*- coding: utf-8 -*-
"""把已生成的长曲裁到 3–5 分钟后重新渲染。"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "model", ROOT / "analysis",
           ROOT / "score", ROOT / "score" / "ms",
           ROOT / "score" / "ms" / "_core", ROOT / "score" / "perform"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import ms_md
import ms_to_s02
import tokenizer
import agent.render as render


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--stem", default="piece")
    ap.add_argument("--seconds", type=float, default=240.0)
    ap.add_argument("--bpm", type=float, default=90.0)
    ap.add_argument("--meter", default="4/4")
    args = ap.parse_args(argv)
    doc = ms_md.load(args.src)
    score, _ = ms_to_s02.to_s02(doc, time_base_us=500_000)
    guq = getattr(score, "grid_units_per_quarter", 480)
    limit = args.seconds * 1_000_000.0 * guq / 500_000
    score.notes = [n for n in score.notes if n.onset < limit]
    toks = tokenizer.tokenize(score, include_ids=False)
    files = render.write_delivery(toks, args.out, args.stem,
                                  bpm=args.bpm, meter=args.meter, render=True)
    end = max((n.onset + n.duration for n in score.notes), default=0)
    print(json.dumps({"notes": len(score.notes),
                      "seconds": round(end * 500_000 / guq / 1_000_000, 1),
                      "files": files}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
