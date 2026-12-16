# -*- coding: utf-8 -*-
"""S02 基础层：结构信号 / 技巧测量 / 形状能量接线。"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parent.parent
for _p in (ROOT, ROOT / "score", ROOT / "score" / "ms",
           ROOT / "score" / "ms" / "_core", ROOT / "score" / "perform",
           ROOT / "score" / "render", ROOT / "score" / "audio",
           ROOT / "score" / "importers", ROOT / "score" / "tools",
           ROOT / "analysis", ROOT / "score" / "scripts"):
    if str(_p) not in _sys.path:
        _sys.path.insert(0, str(_p))

import model_v02 as mv
import s02_api
import s02_features
import s02_shape
import s02_structure
import s02_technique

R = []
def check(name, cond, detail=""):
    R.append((name, bool(cond), detail))


def score_with(notes):
    s = mv.ScoreV02(grid_units_per_quarter=480, time_beats=4, time_beat_type=4)
    s.instruments = [{"id": "P1", "type": "acoustic_grand_piano",
                      "subtype": None, "section": None}]
    s.notes = notes
    return s


PC = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
def n(i, onset, dur, semi, voice="RH"):
    step = PC[semi % 12]
    alter = 1 if "#" in step else 0
    return mv.NoteEvent(id=f"L{i:08d}", onset=onset, duration=dur, voice=voice,
                        staff="treble", measure=onset // 1920,
                        pitch=mv.PitchSpell(step[0], alter, semi // 12 - 1),
                        dynamics_permille=700, release_state="given",
                        instrument_id=1)


# 8 小节：4 小节同形 + 4 小节变化；另加和弦/琶音/音阶
notes = []
k = 1
for bar in range(8):
    base = bar * 1920
    for j, semi in enumerate((60, 62, 64, 65)):
        notes.append(n(k, base + j * 480, 480, semi + (0 if bar < 4 else 2)))
        k += 1
# 3 音和弦
for semi in (60, 64, 67):
    notes.append(n(k, 0, 480, semi)); k += 1
# 琶音 C-E-G-C
for j, semi in enumerate((60, 64, 67, 72)):
    notes.append(n(k, 1920 * 8 + j * 240, 240, semi)); k += 1
# 音阶 C-D-E-F-G-A
for j, semi in enumerate((60, 62, 64, 65, 67, 69)):
    notes.append(n(k, 1920 * 9 + j * 240, 240, semi)); k += 1
s = score_with(notes)

st = s02_structure.analyze(s)
check("F1 结构有特征键", st["feature_keys"] and len(st["feature_keys"]) >= 3)
check("F2 结构有 novelty/residual", len(st["novelty"]) > 0 and len(st["residual"]) > 0)
check("F3 结构给出边界候选", isinstance(st["boundaries"], list) and len(st["boundaries"]) >= 1,
      str(st["boundaries"][:3]))
check("F4 结构周期字段存在", "periodicity" in st and "dominant_period_bars" in st)

tech = s02_technique.analyze(s)
check("F5 和弦计数 >= 1", tech["chords"] >= 1, str(tech["chords"]))
check("F6 琶音计数 >= 1", tech["arpeggios"] >= 1, str(tech["arpeggios"]))
check("F7 音阶走句 >= 1", tech["scale_runs"] >= 1, str(tech["scale_runs"]))
check("F8 技巧密度可计算", tech["technique_density"] >= 0)

shape = s02_shape.analyze(s, probe=None, structure=st, technique=tech)
check("F9 形状特征齐全", all(k in shape["features"] for k in s02_shape.feature_names()))
check("F10 能量项有 shape / 未训练项为 None",
      shape["energy"]["shape"]["irregularity"] >= 0
      and shape["energy"]["style"] is None
      and shape["energy"]["preference"] is None)

p = s02_api.build_payload(s)
check("F11 payload 接入 structure/technique/shape",
      all(k in p for k in ("structure", "technique", "shape", "feature_schema")))
check("F12 feature_schema 三个命名空间",
      all(k in p["feature_schema"] for k in ("structure", "technique", "shape")))

# 确定性
a = s02_api.build_payload(s)
b = s02_api.build_payload(s)
check("F13 两次 payload 一致",
      a["structure"]["boundaries"] == b["structure"]["boundaries"]
      and a["shape"]["features"] == b["shape"]["features"])

check("F14 feature_vector 长度与 schema 一致",
      len(p.get("feature_vector", [])) == len(s02_features.FEATURE_NAMES),
      str(len(p.get("feature_vector", []))))
check("F15 feature_schema 使用统一版本",
      p["feature_schema"]["version"] == s02_features.FEATURE_VERSION
      and p["feature_schema"]["foundation"] == list(s02_features.FEATURE_NAMES))

fail = [r for r in R if not r[1]]
for name, ok_, detail in R:
    if not ok_:
        print(f"[FAIL] {name}  {detail}")
print("=" * 52)
print(f"共 {len(R)} 项：通过 {len(R) - len(fail)}，失败 {len(fail)}")
raise SystemExit(0 if not fail else 1)
