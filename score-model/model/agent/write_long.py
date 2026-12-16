# -*- coding: utf-8 -*-
"""让 A/B 各生成一首 3–5 分钟曲子并渲染。"""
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
from agent.spec import MusicSpec


def duration(score, time_base_us=500_000, guq=None):
    if not score.notes:
        return 0.0
    guq = guq or getattr(score, "grid_units_per_quarter", 480)
    end = max(n.onset + n.duration for n in score.notes)
    return end * time_base_us / float(guq) / 1_000_000.0


def trim(score, seconds, time_base_us=500_000):
    guq = getattr(score, "grid_units_per_quarter", 480)
    limit = seconds * 1_000_000.0 * guq / time_base_us
    score.notes = [n for n in score.notes if n.onset < limit]
    return score


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-new", type=int, default=4500)
    ap.add_argument("--out", default="../../inbox/agent_pieces")
    args = ap.parse_args(argv)
    specs = {
        "A": MusicSpec(bars=64, seconds=240, styles={"classical": 1.0},
                       instruments=["piano"], bpm=84, texture="solo"),
        "B": MusicSpec(bars=64, seconds=240, styles={"modern": 1.0, "pop": 0.3},
                       instruments=["piano", "strings"], bpm=100, texture="chamber"),
    }
    agents = {"A": build_a(with_generator=True), "B": build_b(with_generator=True)}
    outroot = Path(args.out)
    outroot.mkdir(parents=True, exist_ok=True)
    report = {}
    for key in ("A", "B"):
        spec = specs[key]
        toks = agents[key].write(spec, max_new_tokens=args.max_new,
                                 temperature=0.85, top_k=12, stop_on_eos=False)
        score = tokenizer.to_score(toks)
        dur = duration(score)
        if dur > 300:
            score = trim(score, 240)
            toks = tokenizer.tokenize(score, include_ids=False)
            dur = duration(score)
        d = outroot / key
        d.mkdir(parents=True, exist_ok=True)
        files = render.write_delivery(toks, d, key, bpm=spec.bpm,
                                      meter=spec.meter, render=True)
        report[key] = {"tokens": len(toks), "unk": toks.count("<unk>"),
                       "notes": len(score.notes), "seconds": round(dur, 1),
                       "files": files}
    (outroot / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1),
                                         encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
