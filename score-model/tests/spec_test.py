# -*- coding: utf-8 -*-
"""生成规格：时间/ bars / 风格 / 编制 / 速度 → 条件 token。"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parent.parent
for _p in (ROOT, ROOT / "model", ROOT / "model" / "incremental", ROOT / "model" / "pipeline"):
    if str(_p) not in _sys.path:
        _sys.path.insert(0, str(_p))

from agent.agent import AgentConfig, MusicAgent
from agent.spec import MusicSpec

R = []
def check(name, cond, detail=""):
    R.append((name, bool(cond), detail))


s = MusicSpec(bars=32, seconds=90, styles={"classical": 0.6, "jazz": 0.4},
              instruments=["piano", "strings"], texture="chamber",
              difficulty="hard", key_fifths=-2, meter="3/4", bpm=72,
              instrument_counts={"piano": 3, "violin": 5},
              constraints={"max_span": 16, "max_polyphony": 4},
              playability="human_plus", duration_bucket="long",
              movement_index=1, movement_count=4, work_position=0.5)
t = s.condition_tokens()
check("S1 时长/bars", "<bars:32>" in t and "<sec:90.0>" in t)
check("S2 多风格", "<style:classical:0.60>" in t and "<style:jazz:0.40>" in t)
check("S3 多乐器", "<inst_type:piano>" in t and "<inst_type:strings>" in t)
check("S4 速度/拍号", "<bpm:72>" in t and "<meter:3/4>" in t)

class G:
    def __init__(self): self.prompt = None
    def generate(self, prompt, **kw):
        self.prompt = prompt
        return ["<bos>", "<eos>"]

g = G()
a = MusicAgent(AgentConfig("A", 4), generator=g)
a.write(s)
check("S5 Agent 使用条件 prompt", g.prompt == t)

check("S6 纹理/难度", "<texture:chamber>" in t and "<difficulty:hard>" in t)
check("S7 多乐器数量", "<inst_count:piano:3>" in t and "<inst_count:violin:5>" in t)
check("S8 可弹性/约束", "<playability:human_plus>" in t
      and "<constraint:max_span:16>" in t and "<constraint:max_polyphony:4>" in t)
check("S9 时长/乐章/位置", "<duration_bucket:long>" in t
      and "<movement:2/4>" in t and "<work_pos:0.500>" in t)

fail = [r for r in R if not r[1]]
for name, ok_, detail in R:
    if not ok_:
        print(f"[FAIL] {name} {detail}")
print("=" * 52)
print(f"共 {len(R)} 项：通过 {len(R) - len(fail)}，失败 {len(fail)}")
raise SystemExit(0 if not fail else 1)
