# -*- coding: utf-8 -*-
"""生成后约束：token → 校验。"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parent.parent
for _p in (ROOT, ROOT / "model", ROOT / "model" / "incremental",
           ROOT / "model" / "pipeline", ROOT / "analysis",
           ROOT / "score", ROOT / "score" / "ms",
           ROOT / "score" / "ms" / "_core", ROOT / "score" / "perform"):
    if str(_p) not in _sys.path:
        _sys.path.insert(0, str(_p))

from agent.constraints import check_tokens, filter_tokens

R = []
def check(name, cond, detail=""):
    R.append((name, bool(cond), detail))


t = ["<bos>", "<grid:480>", "<meter:4/4>", "<inst:1:piano:->", "<bar:0>",
     "<note>", "<id:L1>", "<t:0>", "<dur:480>", "<voice:RH>",
     "<staff:treble>", "<inst:1>", "<p:C4>", "<dyn:700>", "<rel:given>", "<eos>"]
r = check_tokens(t)
check("K1 合法 token 通过", r["ok"], str(r))
check("K2 音符数", r["notes"] == 1)
check("K3 空谱拒绝", not check_tokens(["<bos>", "<eos>"])["ok"])
good, bad = filter_tokens([t, ["<bos>", "<eos>"]])
check("K4 过滤保留合法", len(good) == 1 and len(bad) == 1)
check("K5 错误有原因", bool(bad[0][1]["errors"]))

fail = [r for r in R if not r[1]]
for name, ok_, detail in R:
    if not ok_:
        print(f"[FAIL] {name} {detail}")
print("=" * 52)
print(f"共 {len(R)} 项：通过 {len(R) - len(fail)}，失败 {len(fail)}")
raise SystemExit(0 if not fail else 1)
