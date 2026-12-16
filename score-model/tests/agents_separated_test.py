# -*- coding: utf-8 -*-
"""A/B 两份 Agent 的落盘区分检查。"""
from __future__ import annotations

import json
import sys as _sys
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parent.parent
for _p in (ROOT, ROOT / "model", ROOT / "model" / "pipeline",
           ROOT / "model" / "incremental"):
    if str(_p) not in _sys.path:
        _sys.path.insert(0, str(_p))

from agent.agent import AgentConfig, MusicAgent

R = []
def check(name, cond, detail=""):
    R.append((name, bool(cond), detail))


base = ROOT / "model"
a = json.loads((base / "agents" / "A" / "config.json").read_text(encoding="utf-8"))
b = json.loads((base / "agents" / "B" / "config.json").read_text(encoding="utf-8"))
check("G1 A/B 配置分离", (base / "agents" / "A" / "config.json").exists()
      and (base / "agents" / "B" / "config.json").exists())
check("G2 名称区分", a["name"] == "A" and b["name"] == "B")
check("G3 seed 区分", a["seed"] != b["seed"])
check("G4 权重目录分离", (base / "agents" / "A" / "weights").is_dir()
      and (base / "agents" / "B" / "weights").is_dir())
check("G5 占位权重文件", (base / "agents" / "A" / "weights" / "perf_model.safetensors").exists()
      and (base / "agents" / "B" / "weights" / "perf_model.safetensors").exists())
check("G6 占位未训练标记", json.loads((base / "agents" / "A" / "weights" / "perf_model.config.json").read_text(
      encoding="utf-8")).get("trained") is False)

ag = MusicAgent(AgentConfig(a["name"], a["feature_dim"], a["n_experts"], a["top_k"], a["seed"]))
bg = ag.clone("B")
check("G7 运行期副本独立", bg.cfg.name == "B" and bg.cfg.seed != ag.cfg.seed)

from agent.a import build_a
from agent.b import build_b
check("G8 A 显式构建", build_a().cfg.name == "A")
check("G9 B 显式构建", build_b().cfg.name == "B")

from agent.storage import load_agent_state
tensors, cfg = load_agent_state(base / "agents" / "A" / "weights" / "perf_model.safetensors")
check("G10 占位权重可加载", cfg.get("trained") is False and "critic.coef" in tensors)
a2 = build_a().load_state(tensors)
check("G11 占位状态可注入 Agent", a2.critic.coef is not None)

fail = [r for r in R if not r[1]]
for name, ok_, detail in R:
    if not ok_:
        print(f"[FAIL] {name} {detail}")
print("=" * 52)
print(f"共 {len(R)} 项：通过 {len(R) - len(fail)}，失败 {len(fail)}")
raise SystemExit(0 if not fail else 1)
