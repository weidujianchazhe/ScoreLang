# -*- coding: utf-8 -*-
"""S03 翻译层：主题档案 / 承诺账本 / 缺口 / 读解。

本文件最重要的几条断言同样是"不该出现的东西不能出现"——
没有分数、没有档位、没有"好听"判断；缺口必须带三种改法且改法里的数字来自这张谱。
"""
from __future__ import annotations

import re
import sys as _sys
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parent.parent
for _p in (ROOT, *(ROOT / _d for _d in ("core", "notation", "transform", "audio",
                                        "render", "tools", "importers", "perform",
                                        "analyze", "ms/_core", "scripts"))):
    if str(_p) not in _sys.path:
        _sys.path.insert(0, str(_p))

import model_v02 as mv
import s03_api
import s03_gaps
import s03_ledger
import s03_read
import s03_themes

R = []


def check(name, cond, detail=""):
    R.append((name, bool(cond), detail))


BAR = 1920
SPELL = [("C", 0), ("C", 1), ("D", 0), ("D", 1), ("E", 0), ("F", 0),
         ("F", 1), ("G", 0), ("G", 1), ("A", 0), ("A", 1), ("B", 0)]


def spell(semi):
    step, alter = SPELL[semi % 12]
    return mv.PitchSpell(step, alter, semi // 12 - 1)


def score_of(bars, *, start_inst=1):
    """bars: [[(半音, 声部), ...], ...] 每个元素是一小节的音。"""
    s = mv.ScoreV02(grid_units_per_quarter=480, time_beats=4, time_beat_type=4)
    s.instruments = [{"id": "P1", "type": "acoustic_grand_piano",
                      "subtype": None, "section": None}]
    k = 0
    for bi, notes in enumerate(bars):
        for i, (semi, voice) in enumerate(notes):
            k += 1
            s.notes.append(mv.NoteEvent(
                id=f"L{k:08d}", onset=bi * BAR + i * 480, duration=480, voice=voice,
                staff=1, measure=bi + 1,
                pitch=spell(semi),
                dynamics_permille=640))
    return s


THEME = [[(60, "RH"), (62, "RH"), (64, "RH"), (65, "RH")],
         [(65, "RH"), (64, "RH"), (62, "RH"), (60, "RH")],
         [(67, "RH"), (69, "RH"), (71, "RH"), (72, "RH")],
         [(72, "RH"), (71, "RH"), (69, "RH"), (67, "RH")]]
OTHER = [[(55, "RH"), (59, "RH"), (62, "RH"), (55, "RH")],
         [(57, "RH"), (60, "RH"), (64, "RH"), (57, "RH")],
         [(52, "RH"), (55, "RH"), (59, "RH"), (52, "RH")],
         [(54, "RH"), (57, "RH"), (60, "RH"), (54, "RH")]]
ALT = [[(50, "RH"), (52, "RH"), (54, "RH"), (56, "RH")],
       [(58, "RH"), (56, "RH"), (54, "RH"), (52, "RH")],
       [(59, "RH"), (61, "RH"), (63, "RH"), (65, "RH")],
       [(64, "RH"), (62, "RH"), (60, "RH"), (58, "RH")]]


def transposed(bars, delta):
    return [[(p + delta, v) for (p, v) in b] for b in bars]


PIECE = THEME + OTHER + ALT + transposed(THEME, 12)

# ── 1) 主题档案 ──────────────────────────────────────────
sc = score_of(PIECE)
th = s03_themes.profile(sc)
check("S1 找到主题", bool(th["themes"]), str(th.get("main")))
t0 = th["themes"][0]
check("S2 主主题长度是 4 小节", t0["length_bars"] == 4, str(t0["length_bars"]))
check("S3 移调再现算同一个主题（共 2 次陈述）", t0["count"] == 2, str(t0["count"]))
check("S4 陈述按小节升序", [s["bar"] for s in t0["statements"]]
      == sorted(s["bar"] for s in t0["statements"]), str([s["bar"] for s in t0["statements"]]))
check("S5 缺席距离按「上次结束→下次开始」算",
      t0["max_gap_bars"] == 8, str(t0["max_gap_bars"]))
check("S6 移调量记下来了（+12）",
      any(s["transpose"] == 12 for s in t0["statements"]),
      str([s["transpose"] for s in t0["statements"]]))
check("S7 开头材料被判为「回来了」",
      (th.get("opening") or {}).get("returned") is True, str(th.get("opening")))

empty = score_of([[(60, "RH")]])
check("S8 空/单音谱不崩", s03_themes.profile(empty).get("themes") == [])

# ── 2) 承诺账本 ──────────────────────────────────────────
lg = s03_ledger.build(sc, payload={"sections": [{"id": "SA", "start_bar": 1,
                                                 "end_bar": len(PIECE)}],
                                   "phrases": [],
                                   "measures": {"facts": {
                                       "piece": {"bars": len(PIECE), "notes": 1,
                                                 "instruments": 1, "key_fifths": 0,
                                                 "meter": [4, 4]},
                                       "relations": {"cadence_candidates": []},
                                       "density": {"per_bar": [4] * len(PIECE)},
                                       "sections": {"count": 1},
                                       "ending": {}},
                                       "violations": []}},
                         themes=th)
items = lg["items"]
check("S9 账本非空且每条都有 id/type/status", bool(items) and all(
    {"id", "type", "status", "claim", "evidence"} <= set(x) for x in items), str(len(items)))
check("S10 主题承诺会记成一条", any(x["type"] == "theme" for x in items),
      str([x["type"] for x in items]))
check("S11 unkept 清单只装 unkept",
      all(x["status"] == "unkept" for x in items if x["id"] in lg["unkept"]),
      str(lg["unkept"]))
banned = {"score", "scores", "metrics", "overall", "grade", "rating", "总分", "得分"}
check("S12 账本里没有任何分数键", not (banned & set(lg)), str(set(lg) & banned))
check("S13 状态词表封闭",
      {x["status"] for x in items} <= {"on_time", "early", "over", "deferred",
                                       "unkept", "not_established"},
      str({x["status"] for x in items}))

# ── 3) 缺口 ──────────────────────────────────────────────
gp = s03_gaps.build(themes=th, ledger=lg,
                    facts={"piece": {"bars": len(PIECE), "notes": 1,
                                     "instruments": 1},
                           "density": {"cv": 0.3, "min": 4, "max": 9},
                           "sections": {"count": 1}, "repetition": {}},
                    violations=[], ending={})
kinds = [g["kind"] for g in gp["gaps"]]
check("S14 主题缺席进了缺口清单", "theme_gap" in kinds, str(kinds))
g0 = next(g for g in gp["gaps"] if g["kind"] == "theme_gap")
check("S15 缺口带三种改法（保守/中等/激进）",
      [f["level"] for f in g0["fixes"]] == ["保守", "中等", "激进"],
      str([f["level"] for f in g0["fixes"]]))
nums = set(re.findall(r"\d+", " ".join(f["text"] for f in g0["fixes"])))
check("S16 改法里的数字来自这张谱（不是死模板）",
      any(1 <= int(n) <= len(PIECE) for n in nums), str(sorted(nums)))
check("S17 缺口位置与实际缺席区间一致",
      g0["span"] == [5, 12], str(g0["span"]))

# ── 4) 读解 ──────────────────────────────────────────────
rd = s03_read.render(name="t", piece={"bars": len(PIECE), "notes": 64, "instruments": 1,
                                      "meter": [4, 4], "key_fifths": 0},
                     themes=th, ledger=lg, gaps=gp["gaps"],
                     sections=[{"id": "SA", "start_bar": 1, "end_bar": 8,
                                "features": {"density": 6, "v_tension_mean": 0.2,
                                             "centroid": 62}},
                               {"id": "SB", "start_bar": 9, "end_bar": len(PIECE),
                                "features": {"density": 9, "v_tension_mean": 0.3,
                                             "centroid": 66}}],
                     violations=[])
check("S18 读解有五段结构", all(k in rd for k in ("一句话", "素材档案", "段落修辞",
                                                  "承诺账本", "缺口清单")), rd[:80])
check("S19 读解里没有评分词", not any(k in rd for k in ("评分", "总分", "得分", "打分")),
      [k for k in ("评分", "总分", "得分", "打分") if k in rd])
check("S20 段落动作都在封闭词表内",
      all(m["move"] in s03_read.MOVES for m in
          s03_read.moves([{"id": "SA", "start_bar": 1, "end_bar": 4,
                           "features": {"density": 5, "v_tension_mean": 0.1,
                                        "centroid": 60}}], th)),
      str(s03_read.MOVES))

# ── 5) 编排与确定性 ──────────────────────────────────────
r1 = s03_api.translate(sc, payload={"sections": [{"id": "SA", "start_bar": 1,
                                                 "end_bar": len(PIECE)}],
                                    "phrases": [],
                                    "measures": {"facts": {
                                        "piece": {"bars": len(PIECE), "notes": 1,
                                                  "instruments": 1, "key_fifths": 0,
                                                  "meter": [4, 4]},
                                        "relations": {"cadence_candidates": []},
                                        "density": {"per_bar": [4] * len(PIECE)},
                                        "sections": {"count": 1},
                                        "ending": {}},
                                        "violations": []}},
                          name="t")
check("S21 translate 出四件套",
      {"themes", "ledger", "gaps", "reading", "moves"} <= set(r1), str(list(r1)))
check("S22 两次结果一致", s03_api.translate(
    sc, payload={"sections": [{"id": "SA", "start_bar": 1, "end_bar": len(PIECE)}],
                 "phrases": [],
                 "measures": {"facts": {
                     "piece": {"bars": len(PIECE), "notes": 1, "instruments": 1,
                               "key_fifths": 0, "meter": [4, 4]},
                     "relations": {"cadence_candidates": []},
                     "density": {"per_bar": [4] * len(PIECE)},
                     "sections": {"count": 1},
                     "ending": {}},
                     "violations": []}},
    name="t") == r1)

print("=" * 52)
bad = [r for r in R if not r[1]]
for n, ok, d in R:
    if not ok:
        print(f"FAIL {n}  {d}")
print(f"共 {len(R)} 项：通过 {len(R) - len(bad)}，失败 {len(bad)}")
