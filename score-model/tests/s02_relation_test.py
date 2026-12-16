# -*- coding: utf-8 -*-
"""S02 关系测量（s02_relation）：重复/织体/音区/时间/曲线/演奏/前后关系。

这些测试只核对**数值是否算对、位置是否指得准**，不核对"好不好"（那不在 S02 里）。
"""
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
import s02_relation as R2
import s02_weights as wt

R = []


def check(name, cond, detail=""):
    R.append((name, bool(cond), detail))


def spell(semi):
    names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
    s = names[semi % 12]
    return mv.PitchSpell(s[0], 1 if "#" in s else 0, semi // 12 - 1)


BAR = 1920   # 480 grid/四分音符 × 4 拍


def score_of(notes, *, voices=None, instruments=None, pedals=None, curves=None):
    """notes: [(onset, duration, semi, voice)]"""
    s = mv.ScoreV02(grid_units_per_quarter=480, time_beats=4, time_beat_type=4)
    s.instruments = instruments or [{"id": "P1", "type": "acoustic_grand_piano",
                                     "subtype": None, "section": None}]
    for i, (onset, dur, semi, voice) in enumerate(notes, 1):
        s.notes.append(mv.NoteEvent(
            id=f"L{i:08d}", onset=onset, duration=dur, voice=voice,
            staff="treble" if semi >= 60 else "bass", measure=onset // BAR,
            pitch=spell(semi), dynamics_permille=800,
            release_state="given", instrument_id=1))
    s.pedal_marks = pedals or []
    s.curves = curves or []
    return s


# ── 1) 重复：逐音比对 ──────────────────────────────────
theme = [(0, 480, 72, "RH"), (480, 480, 74, "RH"), (960, 480, 76, "RH"),
         (1440, 480, 77, "RH"), (1920, 960, 79, "RH")]
same = [(o + 2 * BAR, d, p, v) for o, d, p, v in theme]          # 原样再说一遍
sc = score_of(theme + same)
rep = R2.repetition(sc)
check("P1 逐音相同的段落被认出（最长 2 小节）",
      rep["max_verbatim_bars"] >= 2, str(rep["max_verbatim_bars"]))
check("P2 主题陈述次数 = 2", rep["theme_statements"] == 2, str(rep["theme_statements"]))
check("P3 逐音相同小节占比 > 0", rep["verbatim_bar_ratio"] > 0,
      str(rep["verbatim_bar_ratio"]))
check("P4 给出重复发生的位置（小节号对）",
      rep["theme_at"] and rep["theme_at"][1] == 3, str(rep["theme_at"]))

# 换一个音就不算原样重复
changed = list(theme) + [(o + 2 * BAR, d, p + (1 if k == 2 else 0), v)
                         for k, (o, d, p, v) in enumerate(theme)]
rep2 = R2.repetition(score_of(changed))
check("P5 改一个音后不再记为整段原样重复",
      rep2["max_verbatim_bars"] < rep["max_verbatim_bars"] or
      rep2["verbatim_bar_ratio"] < rep["verbatim_bar_ratio"],
      f"{rep2['max_verbatim_bars']} / {rep2['verbatim_bar_ratio']}")

# 移调：整体 +3
trans = [(o + 2 * BAR, d, p + 3, v) for o, d, p, v in theme]
trp = R2.repetition(score_of(theme + trans))
check("P6 整体移调被记为「移调重复」且给出半音数",
      any(r["semitones"] == 3 for r in trp["transposed_pairs"]),
      str(trp["transposed_pairs"][:2]))

# ── 2) 织体 ────────────────────────────────────────────
two = [(0, 1920, 60, "LH"), (0, 1920, 72, "RH"), (0, 1920, 84, "RH2")]
tex = R2.texture(score_of(two))
check("P7 声部层数 = 3", tex["lines"] == 3, str(tex["lines"]))
check("P8 同时发声峰值 = 3", tex["polyphony_max"] == 3, str(tex["polyphony_max"]))
check("P9 八度叠置被计数", tex["octave_doubling"] >= 1, str(tex["octave_doubling"]))

# ── 3) 音区 ────────────────────────────────────────────
gap = R2.register(score_of([(0, 480, 40, "LH"), (0, 480, 64, "RH")]))
check("P10 25 半音间隔 → 两层 + 1 处断层",
      gap["layer_count"] == 2 and gap["gap_count"] == 1, str(gap["layers"]))
check("P11 断层给出中间空档的半音数",
      gap["gaps"] and gap["gaps"][0]["semitones"] == 24, str(gap["gaps"]))

# ── 4) 时间 ────────────────────────────────────────────
rh = R2.rhythm(score_of([(0, 480, 60, "RH"), (480, 480, 62, "RH"),
                         (960, 480, 64, "RH"), (1440, 480, 65, "RH")]))
check("P12 起音间隔中位 = 1 拍（四分，480 grid/拍）",
      rh["onset_gap_median"] == 1.0, str(rh["onset_gap_median"]))
check("P13 全在拍点 → 切分比例 0",
      rh["syncopation_ratio"] == 0.0, str(rh["syncopation_ratio"]))

# ── 5) 曲线 ────────────────────────────────────────────
cv = [mv.CurveLane(1, "dynamics", 0, 300), mv.CurveLane(1, "dynamics", 1000, 900),
      mv.CurveLane(1, "dynamics", 2000, 400)]
cu = R2.curves(score_of([(0, 1920, 60, "RH")], curves=cv))
check("P14 曲线点数与拐点被算出",
      cu["lanes"] and cu["lanes"][0]["points"] == 3
      and cu["lanes"][0]["direction_changes"] == 1, str(cu["lanes"]))

# ── 6) 演奏 ────────────────────────────────────────────
ped = [mv.PedalMark("D00000001", "sustain", "start", 0, 0, None, "composed", 800),
       mv.PedalMark("D00000002", "sustain", "stop", 1920, 0, None, "composed", 800)]
pf = R2.performance(score_of([(0, 1920, 60, "RH")], pedals=ped))
check("P15 踏板覆盖率 = 100%",
      pf["pedals"]["sustain"]["coverage_ratio"] == 1.0,
      str(pf["pedals"].get("sustain")))

# ── 7) 前后关系（呼应）──────────────────────────────────
phr = [{"id": "A", "start_bar": 1, "end_bar": 1}, {"id": "B", "start_bar": 2, "end_bar": 2}]
rl = R2.relations(score_of([(0, 1920, 72, "RH"), (1920, 1920, 72, "RH")]), phrases=phr)
check("P16 前句尾音 = 后句首音 → 音程 0",
      rl["call_response"] and rl["call_response"][0]["interval"] == 0,
      str(rl["call_response"]))

# ── 8) 确定性 + 阈值可换 ────────────────────────────────
a = R2.analyze(score_of(theme + same))
b = R2.analyze(score_of(theme + same))
check("P17 两次分析完全一致", a == b)

cfg = wt.load()
cfg["relation"]["layer_gap_limit"] = 40
loose = R2.register(score_of([(0, 480, 40, "LH"), (0, 480, 64, "RH")]), weights=cfg)
check("P18 放宽层间隔阈值后不再报断层", loose["gap_count"] == 0, str(loose["gaps"]))

fail = [r for r in R if not r[1]]
for name, ok_, detail in R:
    if not ok_:
        print(f"[FAIL] {name}  {detail}")
print("=" * 52)
print(f"共 {len(R)} 项：通过 {len(R) - len(fail)}，失败 {len(fail)}")
raise SystemExit(0 if not fail else 1)
