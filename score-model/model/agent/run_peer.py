# -*- coding: utf-8 -*-
"""A/B 直接放行：加载两个 Agent，对一批曲谱做互评。"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
for _p in (_ROOT, _ROOT / "model", _ROOT / "model" / "agent",
           _ROOT / "model" / "incremental", _ROOT / "model" / "pipeline",
           _ROOT / "analysis", _ROOT / "score", _ROOT / "score" / "ms",
           _ROOT / "score" / "ms" / "_core", _ROOT / "score" / "perform"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import s02_api
from peer import PeerLoop
from runtime import load_agents


class Candidate:
    def __init__(self, key, features):
        self.key = key
        self.features = features


def load_candidate(path):
    p = Path(path)
    if p.suffix.lower() == ".md":
        import ms_md
        import ms_to_s02
        doc = ms_md.load(p)
        score, _ = ms_to_s02.to_s02(doc, time_base_us=500_000)
        payload = s02_api.build_payload(score)
    elif p.suffix.lower() == ".s02":
        payload = s02_api.payload(p)
    else:
        raise ValueError(f"只接受 .md/.s02：{p}")
    return Candidate(p.stem, payload["feature_vector"])


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=None)
    ap.add_argument("--score", nargs="+", required=True)
    args = ap.parse_args(argv)
    agents = load_agents(args.config)
    candidates = [load_candidate(p) for p in args.score]
    rep = PeerLoop(agents["A"], agents["B"]).step(candidates)
    out = {
        "n": rep.n,
        "consensus": len(rep.consensus),
        "disagreements": len(rep.disagreements),
        "correlation": rep.correlation,
        "disagreement_rate": rep.disagreement_rate,
        "collapsed": rep.collapsed,
        "reasons": rep.reasons,
        "scores": [{"key": c.key, "a": a, "b": b}
                   for c, a, b in zip(candidates, rep.scores_a, rep.scores_b)],
    }
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
