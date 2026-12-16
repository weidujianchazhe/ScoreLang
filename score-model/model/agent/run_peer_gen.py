# -*- coding: utf-8 -*-
"""A/B 生成候选并互评（不训练）。"""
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

import numpy as np
import s02_api
import tokenizer
import weights
from agent.agent import AgentConfig, MusicAgent
from agent.critic import LinearCritic
from agent.peer import PeerLoop
from agent.runtime import load_agents
from agent.spec import MusicSpec


class Candidate:
    def __init__(self, key, features, tokens):
        self.key = key
        self.features = features
        self.tokens = tokens


def make_agent(key, cfg, critic, generator):
    a = MusicAgent(AgentConfig(key, cfg["feature_dim"], cfg["n_experts"],
                               cfg["top_k"], cfg["seed"]), critic=critic)
    a.generator = generator
    return a


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="../../library/peer_reports/peer_001.json")
    ap.add_argument("--max-new", type=int, default=96)
    args = ap.parse_args(argv)

    agents = load_agents(with_generator=True, with_critic=True)
    a, b = agents["A"], agents["B"]

    specs = [
        ("A", MusicSpec(bars=4, styles={"classical": 1.0}, instruments=["piano"], bpm=90)),
        ("B", MusicSpec(bars=4, styles={"pop": 1.0}, instruments=["piano", "strings"], bpm=100)),
        ("A", MusicSpec(bars=4, styles={"jazz": 1.0}, instruments=["piano"], bpm=110)),
        ("B", MusicSpec(bars=4, styles={"rock": 1.0}, instruments=["piano", "synth"], bpm=120)),
        ("A", MusicSpec(bars=4, styles={"classical": 0.6, "pop": 0.4}, instruments=["piano"], bpm=96)),
        ("B", MusicSpec(bars=4, styles={"jazz": 0.5, "modern": 0.5}, instruments=["piano", "strings"], bpm=105)),
    ]
    cands = []
    for who, spec in specs:
        agent = a if who == "A" else b
        toks = agent.write(spec, max_new_tokens=args.max_new, temperature=0.8, top_k=10)
        try:
            score = tokenizer.to_score(toks)
            payload = s02_api.build_payload(score)
            cands.append(Candidate(f"{who}_gen", payload["feature_vector"], toks))
        except Exception as e:
            print(f"skip {who}: {e}")

    if not cands:
        raise SystemExit("没有可评价候选")
    rep = PeerLoop(a, b, tolerance=0.02).step(cands)
    out = {
        "n": rep.n,
        "consensus": len(rep.consensus),
        "disagreements": len(rep.disagreements),
        "correlation": rep.correlation,
        "disagreement_rate": rep.disagreement_rate,
        "collapsed": rep.collapsed,
        "reasons": rep.reasons,
        "scores": [{"key": c.key, "a": x, "b": y,
                    "notes": len(tokenizer.to_score(c.tokens).notes)}
                   for c, x, y in zip(cands, rep.scores_a, rep.scores_b)],
    }
    p = Path(args.out)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
