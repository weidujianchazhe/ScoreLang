# -*- coding: utf-8 -*-
"""B 阶段数据/窗口/配置基础测试（不要求 torch 安装）。"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parent.parent
for _p in (ROOT, ROOT / "model", ROOT / "model" / "lm"):
    if str(_p) not in _sys.path:
        _sys.path.insert(0, str(_p))

import data
import tokenizer
from config import LMConfig

R = []
def check(name, cond, detail=""):
    R.append((name, bool(cond), detail))


toks = ["<bos>"] + [f"<t:{i}>" for i in range(10)] + ["<eos>"]
w = data.windows(toks, context=3, stride=2)
check("L1 窗口数量", len(w) == 5, str(len(w)))
check("L2 窗口目标", w[0][0] == toks[:3] and w[0][1] == toks[3])
check("L3 无 padding", all(len(x) == 3 for x, _ in w))

p1 = data.PieceTokens("p1", toks)
p2 = data.PieceTokens("p2", toks[::-1])
sp = data.split_pieces([p1, p2], ratios=(0.5, 0.25, 0.25), seed=1)
check("L4 切分总数", sum(len(v) for v in sp.values()) == 2)
check("L5 按作品切分", sum(1 for n in sp for p in sp[n] if p.piece_id == "p1") == 1)

v = tokenizer.Vocab.build([toks])
ids = v.encode(toks)
w2 = data.windows(ids, context=4, stride=1)
check("L6 ID 窗口", len(w2) == len(ids) - 4 and w2[0][1] == ids[4])

cfg = LMConfig(vocab_size=len(v), context=4)
check("L7 配置可导出", cfg.to_dict()["context"] == 4 and cfg.vocab_size == len(v))

import model_v02 as mv
s = mv.ScoreV02(grid_units_per_quarter=480, time_beats=4, time_beat_type=4)
s.instruments = [{"id": 1, "type": "piano", "count": 3, "role": "melody"}]
s.notes.append(mv.NoteEvent(id="L1", onset=0, duration=480, voice="RH", staff="treble",
                            measure=0, pitch=mv.PitchSpell("C", 0, 4),
                            dynamics_permille=700, release_state="given", instrument_id=1))
ct = tokenizer.tokenize(s, include_conditions=True)
check("L8 条件 prefix", "<duration_bucket:fragment>" in ct and "<bars:1>" in ct, str(ct[:10]))
check("L9 part/count/role", "<part:p1>" in ct and "<player_count:1:3>" in ct
      and "<role:melody>" in ct, str(ct[:12]))

fail = [r for r in R if not r[1]]
for name, ok_, detail in R:
    if not ok_:
        print(f"[FAIL] {name} {detail}")
print("=" * 52)
print(f"共 {len(R)} 项：通过 {len(R) - len(fail)}，失败 {len(fail)}")
raise SystemExit(0 if not fail else 1)
