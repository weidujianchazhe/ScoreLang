# -*- coding: utf-8 -*-
"""ACV 音素映射测试：拿官方字典逐条对，不是自说自话。

`DICT` 是 `dict-cn-CLI.txt`（ArchiVoice/ACV-diffsinger-Chinese-support，2026-01 版）
的节选，覆盖每个韵母至少一条、以及 zh/z 的 i 同位异音和零声母 y/w/rr 全部三类。

跑法：
    python tests/acv_phonemes_test.py
"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parent.parent
for _p in (ROOT, ROOT / "score" / "audio", ROOT / "score" / "ms", ROOT / "ms/_core",
           ROOT / "score" / "perform", ROOT / "score" / "render", ROOT / "analysis"):
    if str(_p) not in _sys.path:
        _sys.path.insert(0, str(_p))

import acv_phonemes as acv
import ms_author as au
import pinyin as py
import sing_score as ss

R = []


def check(name, cond, detail=""):
    R.append((name, bool(cond), detail))


# 官方字典节选：拼音 → 音素序列
DICT = {
    "zhi": "zh ih", "chi": "ch ih", "shi": "sh ih", "ri": "r ih",
    "zi": "z i0", "ci": "c i0", "si": "s i0",
    "ba": "b a", "bo": "b uo", "ge": "g e", "bi": "b i", "bu": "b u",
    "bai": "b a ii", "bei": "b E ii", "bao": "b A U", "bou": "b O U",
    "ban": "b a N", "ben": "b e N", "bang": "b A ng", "beng": "b e ng",
    "bong": "b O ng", "bia": "b ia", "bie": "b ie", "biao": "b iA U",
    "biu": "b iO U", "bian": "b ie N", "bin": "b I N", "biang": "b iA ng",
    "bing": "b I ng", "biong": "b iO ng", "bua": "b ua", "buo": "b uo",
    "buai": "b ua ii", "bui": "b uE ii", "buan": "b ua N", "bun": "b V N",
    "buang": "b uA ng", "dun": "d V N", "jun": "j yI N", "juan": "j yE N",
    "jue": "j yE", "chang": "ch A ng", "fan": "f a N", "xiang": "x iA ng",
    "qiong": "q iO ng", "yue": "rr E", "yuan": "rr E N", "yun": "yI N",
    "yong": "y O ng", "ya": "y a", "wo": "w O", "yi": "i", "wu": "u",
    "er": "er", "a": "a", "o": "O",
}

bad = []
for syl, want in DICT.items():
    norm = py.normalize(syl)
    ini, fin = py.split_initial(norm)
    # phones_for 只管韵母那一段音素；字典行是「声母 + 韵母」，声母由 ms_to_acv 前置
    seq = ([ini] if ini else []) + list(acv.phones_for(fin, ini))
    got = " ".join(seq)
    if got != want:
        bad.append(f"{syl}: 期望 {want} / 实得 {got}（{ini}+{fin}）")
check("A01 与官方字典逐条一致", not bad, "; ".join(bad[:4]))

rep = acv.coverage_report()
check("A02 46 个韵母全覆盖", not rep["missing"], f"缺 {rep['missing']}")
check("A03 无多余键", not rep["extra"], f"多 {rep['extra']}")

# ── 段级时间：韵尾必须钉在自己的 coda 段上 ──
used, evs, segs = set(), [], []
e, s = au.write_vocal(units=[("initial", "ch", 2), ("medial", "i", 2),
                             ("nucleus", "a", 2), ("coda", "ng", 2)],
                      onset_us=0, duration_us=800_000, semitone=60, used_ids=used)
evs += e
segs += s
doc = au.to_document(evs, instruments=[au.make_instrument("P1", "soprano")], segments=segs)
note = ss.build_schedule(doc).notes[0]
units = acv.ms_to_acv(note.phones, initial="ch", final="iang")
check("A04 音素序列", [u.phone for u in units] == ["ch", "iA", "ng"],
      str([u.phone for u in units]))
coda = next(p for p in note.phones if p.kind == "coda")
tail = units[-1]
check("A05 韵尾时间 = coda 段", (tail.start_us, tail.end_us) == (coda.start_us, coda.end_us),
      f"{tail.start_us}-{tail.end_us} vs {coda.start_us}-{coda.end_us}")
lead = [p for p in note.phones if p.kind in ("medial", "nucleus")]
check("A06 介音+韵腹合并取其并集",
      (units[1].start_us, units[1].end_us) == (lead[0].start_us, lead[-1].end_us),
      f"{units[1].start_us}-{units[1].end_us}")

# 无韵尾段时按比例分（ai 这类复韵母）
used2, evs2, segs2 = set(), [], []
e2, s2 = au.write_vocal(units=[("initial", "b", 1), ("nucleus", "a", 1)],
                        onset_us=0, duration_us=600_000, semitone=60, used_ids=used2)
evs2 += e2
segs2 += s2
d2 = au.to_document(evs2, instruments=[au.make_instrument("P1", "soprano")], segments=segs2)
n2 = ss.build_schedule(d2).notes[0]
u2 = acv.ms_to_acv(n2.phones, initial="b", final="ai")
fin_end = max(p.end_us for p in n2.phones)
check("A07 复韵母按比例分配", [u.phone for u in u2] == ["b", "a", "ii"]
      and u2[1].start_us < u2[2].start_us and u2[2].end_us == fin_end
      and (u2[2].end_us - u2[2].start_us) < (u2[1].end_us - u2[1].start_us),
      str([(u.phone, u.start_us, u.end_us) for u in u2]))
check("A08 时间不越界", all(0 <= u.start_us <= u.end_us <= 600_000 for u in u2),
      str([(u.start_us, u.end_us) for u in u2]))

# ── 全部 46 个韵母都能出序列 ──
empty = [f for f in py.FINALS if not acv.phones_for(f, "b")]
check("A09 每个韵母都能出音素", not empty, str(empty[:5]))

# 未知韵母不抛异常
check("A10 未知韵母有兜底", acv.phones_for("xyz", "b") == ("xyz",))

fails = [r for r in R if not r[1]]
print("=" * 52)
for name, ok, detail in R:
    print(f"{'✓' if ok else '✗'} {name}" + (f"   [{detail}]" if detail and not ok else ""))
print("=" * 52)
print(f"共 {len(R)} 项：通过 {len(R)-len(fails)}，失败 {len(fails)}")
_sys.exit(1 if fails else 0)
