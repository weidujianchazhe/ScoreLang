# -*- coding: utf-8 -*-
"""双 Agent 联合训练骨架：共识更新 / 分歧待审 / 交替。"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parent.parent
for _p in (ROOT, ROOT / "model", ROOT / "model" / "incremental", ROOT / "model" / "pipeline"):
    if str(_p) not in _sys.path:
        _sys.path.insert(0, str(_p))

import numpy as np
from agent.agent import AgentConfig, MusicAgent
from agent.critic import LinearCritic
from agent.joint import JointConfig, JointTrainer

R = []
def check(name, cond, detail=""):
    R.append((name, bool(cond), detail))


def mk(name, w):
    return MusicAgent(AgentConfig(name, 2), critic=LinearCritic(
        np.asarray(w, dtype=np.float32), 0, np.zeros(2), np.ones(2)))

a = mk("A", [1, 0]); b = mk("B", [0, 1])
class C:
    def __init__(self, x): self.features = np.asarray(x, dtype=float)

cands = [C([1, 0]), C([0, 1]), C([1, 1])]
j = JointTrainer(a, b, config=JointConfig(alternating=True))
s = j.step(cands)
check("J1 共识步骤", s.consensus_n == 1 and "A" in s.updated)
check("J2 分歧待审", s.pending_n == 2 and len(j.pending) == 2)
check("J3 交替未立即更新 B", "B" not in s.updated)
b_old = b.critic.coef.copy()
check("J4 B 权重未变", np.allclose(b.critic.coef, b_old))
check("J5 step_b 更新 B", j.step_b() == "B" and not np.allclose(b.critic.coef, b_old))

# 完全相同的评分 → 塌缩，跳过更新
same = [C([1, 1])]
j2 = JointTrainer(a, b)
s2 = j2.step(same)
check("J6 塌缩跳过", s2.skipped or s2.updated == [])

fail = [r for r in R if not r[1]]
for name, ok_, detail in R:
    if not ok_:
        print(f"[FAIL] {name} {detail}")
print("=" * 52)
print(f"共 {len(R)} 项：通过 {len(R) - len(fail)}，失败 {len(fail)}")
raise SystemExit(0 if not fail else 1)
