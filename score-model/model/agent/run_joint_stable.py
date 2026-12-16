# -*- coding: utf-8 -*-
"""可重复、带锚点的 critic 联合训练。"""
from __future__ import annotations

import argparse
import copy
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
import weights
from agent.joint import JointConfig, JointTrainer
from agent.peer import PeerLoop
from agent.runtime import load_agents
from features.dataset import load_labeled
from features.train_dual_critics import main as train_dual


class Candidate:
    def __init__(self, key, features):
        self.key = key
        self.features = np.asarray(features, dtype=np.float64)


def evaluate(agents, cands, *, tolerance):
    rep = PeerLoop(agents["A"], agents["B"], tolerance=tolerance).step(cands)
    return rep


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--tolerance", type=float, default=0.2)
    ap.add_argument("--peer-weight", type=float, default=0.3)
    ap.add_argument("--out", default="../library/peer_reports/critic_stable.json")
    ap.add_argument("--anchors", default=None)
    args = ap.parse_args(argv)

    # 固定起点：每次重新训练同一对 critic
    train_dual()
    agents = load_agents(with_generator=False, with_critic=True)
    anchors_path = Path(args.anchors) if args.anchors else (
        ROOT.parent / "library" / "anchors" / "rule_anchors.jsonl")
    if anchors_path.exists():
        rows = [json.loads(x) for x in anchors_path.read_text(encoding="utf-8").splitlines()
                if x.strip()]
        cands = [Candidate(r["key"], r["x"]) for r in rows]
        anchors = {i: float(r["y"]) for i, r in enumerate(rows)}
    else:
        rows = load_labeled(ROOT.parent / "library")
        cands = [Candidate(r["key"], r["x"]) for r in rows]
        anchors = {i: float(r["y"]) for i, r in enumerate(rows)}

    history = []
    for rnd in range(args.rounds):
        before = evaluate(agents, cands, tolerance=args.tolerance)
        base_a = copy.deepcopy(agents["A"].critic)
        base_b = copy.deepcopy(agents["B"].critic)
        tr = JointTrainer(agents["A"], agents["B"],
                          config=JointConfig(peer_weight=args.peer_weight,
                                             alternating=True),
                          tolerance=args.tolerance)
        sa = tr.step(cands, anchor=anchors)
        sb = tr.step_b()
        after = evaluate(agents, cands, tolerance=args.tolerance)
        # 回归/塌缩保护
        if after.collapsed or (after.correlation is not None and abs(after.correlation) > 0.98):
            agents["A"].critic = base_a
            agents["B"].critic = base_b
            history.append({"round": rnd, "action": "rollback",
                            "before": vars(before), "after": vars(after),
                            "reason": "collapse"})
            break
        history.append({
            "round": rnd, "action": "step",
            "consensus_before": len(before.consensus),
            "disagreements_before": len(before.disagreements),
            "corr_before": before.correlation,
            "corr_after": after.correlation,
            "consensus_after": len(after.consensus),
            "updated_a": sa.updated, "updated_b": sb,
            "anchor_n": len(anchors),
        })
        for key in ("A", "B"):
            cp = ROOT / "model" / "agents" / key / "weights" / "critic.safetensors"
            weights.save_weights(cp, agents[key].critic.state_dict(), {
                "model_type": "feature_ridge", "view": key,
                "stage": "critic_joint", "round": rnd, "trained": False,
                "indices": agents[key].critic.indices,
            })
    report = {"rounds": history, "n": len(cands), "anchors": len(anchors),
              "tolerance": args.tolerance, "peer_weight": args.peer_weight}
    p = Path(args.out)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
