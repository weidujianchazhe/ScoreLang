# -*- coding: utf-8 -*-
"""多乐器/乐团：不能把 3 台钢琴当成一个人的手。"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parent.parent
for _p in (ROOT, ROOT / "analysis", ROOT / "score",
           ROOT / "score" / "ms", ROOT / "score" / "ms" / "_core",
           ROOT / "score" / "perform"):
    if str(_p) not in _sys.path:
        _sys.path.insert(0, str(_p))

import model_v02 as mv
import s02_fingering
import s02_to_ms
import ms_realization
from ms_model import MSDocument, Instrument, Event, Pitch, Dynamics

R = []
def check(name, cond, detail=""):
    R.append((name, bool(cond), detail))


def spell(semi):
    step = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"][semi % 12]
    return mv.PitchSpell(step[0], 1 if "#" in step else 0, semi // 12 - 1)


s = mv.ScoreV02(grid_units_per_quarter=480, time_beats=4, time_beat_type=4)
s.instruments = [{"id": 1, "type": "acoustic_grand_piano"},
                 {"id": 2, "type": "acoustic_grand_piano"},
                 {"id": 3, "type": "acoustic_grand_piano"}]
for i, (iid, semi) in enumerate(((1, 30), (2, 60), (3, 90)), 1):
    s.notes.append(mv.NoteEvent(id=f"L{i:08d}", onset=0, duration=480,
                                voice="RH", staff="treble", measure=0,
                                pitch=spell(semi), dynamics_permille=700,
                                release_state="given", instrument_id=iid))
f = s02_fingering.analyze(s)
check("M1 三台钢琴分别算", f["windows"] and f["windows"][0]["hand_span"] == 0,
      str(f["windows"][0]))
check("M2 不合成超人手", f["windows"][0]["stretch"] == 0)

same = mv.ScoreV02(grid_units_per_quarter=480, time_beats=4, time_beat_type=4)
same.instruments = [{"id": 1, "type": "acoustic_grand_piano"}]
for i, semi in enumerate((30, 60, 90), 1):
    same.notes.append(mv.NoteEvent(id=f"L{i:08d}", onset=0, duration=480,
                                   voice="RH", staff="treble", measure=0,
                                   pitch=spell(semi), dynamics_permille=700,
                                   release_state="given", instrument_id=1))
f2 = s02_fingering.analyze(same)
check("M3 同一台钢琴大跨度和弦仍报警", f2["windows"][0]["hard"] > 0,
      str(f2["windows"][0]))

doc, _ = s02_to_ms.from_s02(s, time_base_us=500_000)
errs = ms_realization.check_realization(doc)
check("M4 多钢琴不报 R-3", not any("R-3" in e for e in errs), str(errs[:2]))
check("M5 多钢琴事件保留", len(doc.events) == 3)

fail = [r for r in R if not r[1]]
for name, ok_, detail in R:
    if not ok_:
        print(f"[FAIL] {name} {detail}")
print("=" * 52)
print(f"共 {len(R)} 项：通过 {len(R) - len(fail)}，失败 {len(fail)}")
raise SystemExit(0 if not fail else 1)
