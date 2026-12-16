# -*- coding: utf-8 -*-
"""扩大候选并跑一次 critic 侧 joint update。"""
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

import s02_api
import tokenizer
import weights
from agent.constraints import check_tokens
from agent.joint import JointConfig, JointTrainer
from agent.peer import PeerLoop
from agent.runtime import load_agents
from agent.spec import MusicSpec


class Candidate:
    def __init__(self, key, features, tokens):
        self.key = key
        self.features = features
        self.tokens = tokens


def make_specs():
    styles = ["classical", "pop", "rock", "jazz", "modern"]
    insts = [["piano"], ["piano", "strings"], ["piano", "synth"]]
    out = []
    for i, st in enumerate(styles):
        out.append(MusicSpec(bars=4, styles={st: 1.0}, instruments=insts[i % len(insts)], bpm=90 + i * 6))
        out.append(MusicSpec(bars=8, styles={st: 0.7, "modern": 0.3}, instruments=insts[(i + 1) % len(insts)], bpm=100 + i * 4))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="../library/peer_reports/joint_001.json")
    ap.add_argument("--max-new", type=int, default=64)
    ap.add_argument("--tolerance", type=float, default=0.08)
    args = ap.parse_args(argv)
    agents = load_agents(with_generator=True, with_critic=True)
    a, b = agents["A"], agents["B"]
    specs = make_specs()
    cands = []
    for i, spec in enumerate(specs):
        for who, agent in (("A", a), ("B", b)):
            try:
                toks = agent.write(spec, max_new_tokens=args.max_new, temperature=0.85, top_k=12)
                if not check_tokens(toks)["ok"]:
                    continue
                payload = s02_api.build_payload(tokenizer.to_score(toks))
                cands.append(Candidate(f"{who}_{i}", payload["feature_vector"], toks))
            except Exception:
                continue
    if not cands:
        raise SystemExit("没有候选")
    before = PeerLoop(a, b, tolerance=args.tolerance).step(cands)
    tr = JointTrainer(a, b, config=JointConfig(alternating=True),
                      tolerance=args.tolerance)
    step_a = tr.step(cands)
    step_b = tr.step_b()
    after = PeerLoop(a, b, tolerance=args.tolerance).step(cands)

    def ser(rep):
        return {"n": rep.n, "consensus": len(rep.consensus),
                "disagreements": len(rep.disagreements),
                "correlation": rep.correlation,
                "disagreement_rate": rep.disagreement_rate,
                "collapsed": rep.collapsed, "reasons": rep.reasons}

    out = {
        "candidates": len(cands),
        "before": ser(before),
        "joint_a": {"updated": step_a.updated, "consensus": step_a.consensus_n,
                    "pending": step_a.pending_n, "skipped": step_a.skipped},
        "joint_b": step_b,
        "after": ser(after),
    }
    p = Path(args.out)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    # 保存更新后的 critic，不覆盖 Agent skeleton
    for key, agent in (("A", a), ("B", b)):
        cp = ROOT / "model" / "agents" / key / "weights" / "critic.safetensors"
        weights.save_weights(cp, agent.critic.state_dict(), {
            "model_type": "feature_ridge", "view": key,
            "stage": "critic_joint", "trained": False,
            "indices": agent.critic.indices,
        })
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
