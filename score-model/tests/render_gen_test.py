# -*- coding: utf-8 -*-
"""生成 token → ScoreV02 → MS markdown 的渲染前链路。"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parent.parent
for _p in (ROOT, ROOT / "model", ROOT / "model" / "incremental",
           ROOT / "model" / "pipeline",
           ROOT / "analysis", ROOT / "score", ROOT / "score" / "ms",
           ROOT / "score" / "ms" / "_core", ROOT / "score" / "perform"):
    if str(_p) not in _sys.path:
        _sys.path.insert(0, str(_p))

import agent.render as R
import tokenizer

R_ = []
def check(name, cond, detail=""):
    R_.append((name, bool(cond), detail))


toks = ["<bos>", "<grid:480>", "<meter:4/4>", "<inst:1:piano:->",
        "<bar:0>", "<note>", "<id:L1>", "<t:0>", "<dur:480>",
        "<voice:RH>", "<staff:treble>", "<inst:1>", "<p:C4>",
        "<dyn:700>", "<rel:given>", "<eos>"]
score = tokenizer.to_score(toks)
check("R1 token→score", len(score.notes) == 1 and score.notes[0].pitch.spelling == "C4")
check("R2 乐器规范化", score.instruments[0]["type"] == "acoustic_grand_piano")
md = R.tokens_to_md(toks)
check("R3 token→MS md", "ms: 1" in md and "C4" in md)

fail = [r for r in R_ if not r[1]]
for name, ok_, detail in R_:
    if not ok_:
        print(f"[FAIL] {name} {detail}")
print("=" * 52)
print(f"共 {len(R_)} 项：通过 {len(R_) - len(fail)}，失败 {len(fail)}")
raise SystemExit(0 if not fail else 1)
