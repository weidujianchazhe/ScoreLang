# -*- coding: utf-8 -*-
"""WorkPlanner / Section / S02 多尺度目标。"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parent.parent
for _p in (ROOT, ROOT / "model", ROOT / "model" / "agent",
           ROOT / "analysis"):
    if str(_p) not in _sys.path:
        _sys.path.insert(0, str(_p))

import numpy as np
import model_v02 as mv
from spec import MusicSpec
from planning import WorkPlanner
import s02_multiscale

R = []
def check(name, cond, detail=""):
    R.append((name, bool(cond), detail))


spec = MusicSpec(bars=64, seconds=1200, bpm=90, meter="4/4")
plan = WorkPlanner(target_movement_minutes=5).plan(spec)
check("P1 超长曲多乐章", len(plan.movements) >= 3, str(len(plan.movements)))
check("P2 每乐章有 section", all(len(m.sections) >= 1 for m in plan.movements))
check("P3 位置覆盖", plan.movements[0].start_bar == 0
      and plan.movements[-1].end_bar == plan.total_bars)
check("P4 时长桶", plan.bucket == "epic", plan.bucket)
check("P5 planner token", "<duration_bucket:epic>" in plan.tokens())


def score(bars=20):
    s = mv.ScoreV02(grid_units_per_quarter=480, time_beats=4, time_beat_type=4)
    s.instruments = [{"id": 1, "type": "piano"}]
    for i in range(bars * 4):
        s.notes.append(mv.NoteEvent(
            id=f"L{i:08d}", onset=i * 480, duration=480, voice="RH",
            staff="treble", measure=i // 4,
            pitch=mv.PitchSpell("C", 0, 4), dynamics_permille=700,
            release_state="given", instrument_id=1))
    return s

t = s02_multiscale.build_scale_targets(score(30))
check("P6 多尺度维度", t.shape == (128,), str(t.shape))
check("P7 多尺度有限", np.isfinite(t).all())
check("P8 多尺度命名", len(s02_multiscale.names()) == 128)

fail = [r for r in R if not r[1]]
for name, ok_, detail in R:
    if not ok_:
        print(f"[FAIL] {name} {detail}")
print("=" * 52)
print(f"共 {len(R)} 项：通过 {len(R) - len(fail)}，失败 {len(fail)}")
raise SystemExit(0 if not fail else 1)
