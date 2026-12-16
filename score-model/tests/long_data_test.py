# -*- coding: utf-8 -*-
"""长曲分层/时长桶/段样本。"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parent.parent
for _p in (ROOT, ROOT / "model", ROOT / "model" / "lm",
           ROOT / "analysis"):
    if str(_p) not in _sys.path:
        _sys.path.insert(0, str(_p))

import model_v02 as mv
from schema.hierarchy import duration_bucket
from lm.long_data import split_score

R = []
def check(name, cond, detail=""):
    R.append((name, bool(cond), detail))


def score(bars=100):
    s = mv.ScoreV02(grid_units_per_quarter=480, time_beats=4, time_beat_type=4)
    s.instruments = [{"id": 1, "type": "piano"}]
    for i in range(bars * 4):
        s.notes.append(mv.NoteEvent(
            id=f"L{i:08d}", onset=i * 480, duration=480, voice="RH",
            staff="treble", measure=i // 4,
            pitch=mv.PitchSpell("C", 0, 4), dynamics_permille=700,
            release_state="given", instrument_id=1))
    return s


check("L1 时长桶 short", duration_bucket(120) == "short")
check("L2 时长桶 epic", duration_bucket(1800) == "epic")
check("L3 超长曲切段", len(split_score(score(300), "w1", max_bars=16)) > 1)
check("L4 段带位置", all(0.0 <= x.position <= 1.0 for x in split_score(score(300), "w1", max_bars=16)))
check("L5 段 token 带 hierarchy",
      any("<duration_bucket:long>" in x.tokens for x in split_score(score(300), "w1", max_bars=16)))
check("L6 短曲整曲", len(split_score(score(4), "w2", max_bars=64)) == 1)

fail = [r for r in R if not r[1]]
for name, ok_, detail in R:
    if not ok_:
        print(f"[FAIL] {name} {detail}")
print("=" * 52)
print(f"共 {len(R)} 项：通过 {len(R) - len(fail)}，失败 {len(fail)}")
raise SystemExit(0 if not fail else 1)
