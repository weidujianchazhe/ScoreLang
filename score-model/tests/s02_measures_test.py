# -*- coding: utf-8 -*-
"""S02 结构测量表（s02_measures）：只给数值与约束违反，**不给分、不分档**。

本文件最重要的几条断言是"不该出现的东西不能出现"——
没有 metrics、没有 0..1 分、没有 高/中/低、没有加权总分。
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
import s02_measures as M
import s02_weights as wt

R = []


def check(name, cond, detail=""):
    R.append((name, bool(cond), detail))


def spell(semi):
    names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
    s = names[semi % 12]
    return mv.PitchSpell(s[0], 1 if "#" in s else 0, semi // 12 - 1)


BAR = 1920


def score_of(notes, *, pedals=None, instruments=None):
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
    return s


# 一首简单的两段曲子：每段 2 小节，第二段是第一段的逐音复述
theme = []
for b in (0, 1):
    for k, semi in enumerate([72, 74, 76, 77]):
        theme.append((b * BAR + k * 480, 480, semi, "RH"))
notes = list(theme) + [(o + 2 * BAR, d, p, v) for o, d, p, v in theme]
notes.append((0, 2 * BAR, 48, "LH"))
sc = score_of(notes)
sections = [{"id": "SA", "start_bar": 1, "end_bar": 2},
            {"id": "SB", "start_bar": 3, "end_bar": 4}]
m = M.describe(sc, sections=sections)

# ── 1) 结构：必须有 facts / violations，绝不能有分 ────────
check("M1 有 facts 与 violations",
      isinstance(m.get("facts"), dict) and isinstance(m.get("violations"), list))
for banned in ("metrics", "labels", "overall", "score", "confidence"):
    check(f"M2 输出里没有 `{banned}`（不生产分数/档位）", banned not in m,
          str(list(m.keys())))

f = m["facts"]
for dom in ("piece", "density", "sections", "repetition", "texture",
            "register", "rhythm", "curves", "performance", "relations", "ending"):
    check(f"M3 facts 含 `{dom}` 域", dom in f, str(list(f.keys())))

# ── 2) 数值口径 ─────────────────────────────────────────
check("M4 音节数正确", f["piece"]["notes"] == len(sc.notes), str(f["piece"]))
check("M5 密度均值 = 逐小节序列的均值（可复算）",
      f["density"]["mean"] == round(sum(f["density"]["per_bar"])
                                    / len(f["density"]["per_bar"]), 2),
      f"{f['density']['mean']} vs {f['density']['per_bar']}")
check("M6 段长序列与给定段落一致", f["sections"]["lengths"] == [2, 2],
      str(f["sections"]["lengths"]))
check("M7 段长完全相等 → CV = 0（这是事实，不是好/坏）",
      f["sections"]["length_cv"] == 0.0, str(f["sections"]["length_cv"]))
check("M8 重复：主题被认成 2 遍", f["repetition"]["theme_statements"] == 2,
      str(f["repetition"]))

# ── 3) 约束违反：是"谱面自相矛盾"，不是"分低" ────────────
gap_sc = score_of([(0, 480, 40, "LH"), (0, 480, 70, "RH")])
mg = M.describe(gap_sc)
check("M9 音区断层被记为 register_gap",
      "register_gap" in mg["violation_codes"], str(mg["violation_codes"]))
check("M10 违反项带位置（小节/半音区间）",
      any("between" in v["where"] for v in mg["violations"]), str(mg["violations"][:1]))

ov = score_of([(0, 960, 60, "RH"), (480, 960, 60, "RH")])
mo = M.describe(ov)
check("M11 同键重叠被记为 same_pitch_overlap",
      "same_pitch_overlap" in mo["violation_codes"], str(mo["violation_codes"]))

dup = score_of([(0, 960, 60, "RH"), (0, 960, 60, "RH")])   # 同一个音写了两遍
md = M.describe(dup)
check("M11b 同一个音写两遍 → duplicate_note（不与重叠混算）",
      md["violation_codes"] == ["duplicate_note"], str(md["violation_codes"]))
check("M11c 每个违反码都有中文解释",
      all(c in md["violation_explain"] for c in md["violation_codes"]),
      str(md["violation_explain"]))

ped = [mv.PedalMark("D00000001", "sustain", "start", 0, 0, None, "composed", 800),
       mv.PedalMark("D00000002", "sustain", "stop", 960, 0, None, "composed", 800),
       mv.PedalMark("D00000003", "sustain", "start", 972, 0, None, "composed", 800),
       mv.PedalMark("D00000004", "sustain", "stop", 1920, 0, None, "composed", 800)]
mp = M.describe(score_of([(0, 1920, 60, "RH")], pedals=ped))
check("M12 踏板串联（间隙 12 grid = 0.025 拍）被记 pedal_chain",
      "pedal_chain" in mp["violation_codes"], str(mp["violation_codes"]))
check("M13 违反计数与明细一致",
      mp["violation_counts"].get("pedal_chain") == 1, str(mp["violation_counts"]))

span_sc = score_of([(0, 480, 60, "RH"), (0, 480, 77, "RH")])
ms = M.describe(span_sc)
check("M14 键盘乐器单手 17 半音（超十度提示线）→ hand_stretch",
      "hand_stretch" in ms["violation_codes"], str(ms["violation_codes"]))
check("M15 明细最多 20 条，计数给全",
      len(mp["violations"]) <= 20, str(len(mp["violations"])))

# ── 4) 文本与确定性 ─────────────────────────────────────
txt = M.to_text(m)
check("M16 文本含规模/重复/约束几行",
      all(k in txt for k in ("规模", "重复", "约束")), txt[:120])
check("M17 两次结果一致", M.describe(sc, sections=sections) == m)
check("M18 说明里明确「不给分」", "不给分" in m["note"] or "不描述好坏" in m["note"],
      m["note"])

# ── 5) 权重可换：层间隔阈值 ─────────────────────────────
cfg = wt.load()
cfg["relation"]["layer_gap_limit"] = 40
loose = M.describe(gap_sc, weights=cfg)
check("M19 放宽层间隔后不再报 register_gap",
      "register_gap" not in loose["violation_codes"], str(loose["violation_codes"]))

fail = [r for r in R if not r[1]]
for name, ok_, detail in R:
    if not ok_:
        print(f"[FAIL] {name}  {detail}")
print("=" * 52)
print(f"共 {len(R)} 项：通过 {len(R) - len(fail)}，失败 {len(fail)}")
raise SystemExit(0 if not fail else 1)
