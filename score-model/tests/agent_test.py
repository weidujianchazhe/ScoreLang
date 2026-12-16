# -*- coding: utf-8 -*-
"""双 Agent：互评 / 共识 / 分歧 / 复制 / 塌缩监控。"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parent.parent
for _p in (ROOT, ROOT / "model",
           ROOT / "model" / "incremental", ROOT / "model" / "pipeline"):
    if str(_p) not in _sys.path:
        _sys.path.insert(0, str(_p))

import numpy as np
from agent import diversity as D
from agent.agent import MusicAgent, AgentConfig
from agent.critic import LinearCritic
from agent.peer import PeerLoop

R = []
def check(name, cond, detail=""):
    R.append((name, bool(cond), detail))


def crit(w):
    return LinearCritic(np.asarray(w, dtype=np.float32), 0.0,
                        np.zeros(len(w)), np.ones(len(w)))

a = MusicAgent(AgentConfig("A", 2, 4, seed=1), critic=crit([1.0, 0.0]))
b = MusicAgent(AgentConfig("B", 2, 4, seed=2), critic=crit([0.0, 1.0]))
class C:
    def __init__(self, x): self.features = np.asarray(x, dtype=np.float64)

cands = [C([1, 0]), C([0, 1]), C([1, 1])]
loop = PeerLoop(a, b, tolerance=0.01)
rep = loop.step(cands)
check("A1 双方评分", len(rep.scores_a) == 3 and len(rep.scores_b) == 3)
check("A2 分歧被识别", len(rep.disagreements) == 2, str(rep.disagreements))
check("A3 共识样本识别", len(rep.consensus) == 1, str(len(rep.consensus)))
check("A4 相关性可用", rep.correlation is not None)

b2 = a.clone("B2")
check("A5 克隆独立", b2.critic.coef is not a.critic.coef)
b2.critic.coef[0] = 99.0
check("A6 修改不污染原模型", a.critic.coef[0] == 1.0)

same = [C([1, 1])]
rep2 = PeerLoop(a, b2).step(same)
check("A7 单候选可评估", rep2.n == 1)
check("A8 塌缩检测字段", isinstance(rep2.collapsed, bool))

check("A9 相关性函数", D.score_correlation([1, 2, 3], [1, 2, 3]) is not None)
check("A10 分歧率", D.disagreement_rate([1, 2], [1, 3], tolerance=0.5) == 0.5)

try:
    a.write()
    _no_gen = False
except RuntimeError:
    _no_gen = True
check("A11 无生成器明确报错", _no_gen)

fail = [r for r in R if not r[1]]
for name, ok_, detail in R:
    if not ok_:
        print(f"[FAIL] {name} {detail}")
print("=" * 52)
print(f"共 {len(R)} 项：通过 {len(R) - len(fail)}，失败 {len(fail)}")
raise SystemExit(0 if not fail else 1)
