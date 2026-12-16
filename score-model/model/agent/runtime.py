# -*- coding: utf-8 -*-
"""从 agents/A、agents/B 的 config 直接实例化两个 Agent。"""
from __future__ import annotations

import json
from pathlib import Path

try:
    from .agent import AgentConfig, MusicAgent
except ImportError:  # 直接以顶层模块运行时
    from agent.agent import AgentConfig, MusicAgent


def load_agents(config_path=None, *, with_generator: bool = False,
                with_critic: bool = True):
    root = Path(__file__).resolve().parents[1]  # model/
    out = {}
    for key in ("A", "B"):
        p = root / "agents" / key / "config.json"
        if not p.exists():
            raise FileNotFoundError(f"缺少 Agent 配置：{p}")
        c = json.loads(p.read_text(encoding="utf-8"))
        cfg = AgentConfig(c["name"], int(c["feature_dim"]), int(c["n_experts"]),
                          int(c["top_k"]), int(c["seed"]))
        agent = MusicAgent(cfg)
        if with_critic:
            cp = root / "agents" / key / "weights" / "critic.safetensors"
            if cp.exists():
                import weights
                try:
                    from .critic import LinearCritic
                except ImportError:
                    from agent.critic import LinearCritic
                tensors, cfg = weights.load_weights(cp)
                agent.critic = LinearCritic.from_state(tensors, indices=cfg.get("indices"))
        if with_generator:
            gp = root / "agents" / key / "generator" / "perf_model.safetensors"
            if gp.exists():
                try:
                    from .lm_generator import LMGenerator
                except ImportError:
                    from agent.lm_generator import LMGenerator
                agent.generator = LMGenerator.from_checkpoint(
                    gp, gp.with_name("vocab.json"))
        out[key] = agent
    return out
