# -*- coding: utf-8 -*-
"""Agent 权重读写：占位文件可被训练覆盖。"""
from __future__ import annotations

import json
from pathlib import Path

import weights


def save_agent(agent, path, *, extra=None):
    cfg = {
        "model_type": "agent",
        "trained": True,
        "name": agent.cfg.name,
        "feature_dim": agent.cfg.feature_dim,
        "n_experts": agent.cfg.n_experts,
        "top_k": agent.cfg.top_k,
        "seed": agent.cfg.seed,
        **(extra or {}),
    }
    return weights.save_weights(path, agent.state_dict(), cfg)


def load_agent_state(path):
    tensors, cfg = weights.load_weights(path)
    if cfg.get("model_type") not in ("agent", "agent_skeleton"):
        raise ValueError(f"不是 Agent 权重：{cfg.get('model_type')}")
    return tensors, cfg


def mark_trained(path, *, trained=True):
    p = Path(path).with_suffix(".config.json")
    cfg = json.loads(p.read_text(encoding="utf-8"))
    cfg["trained"] = bool(trained)
    p.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
