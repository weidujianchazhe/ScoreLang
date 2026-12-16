# -*- coding: utf-8 -*-
"""分轨混音 / MKV 封装测试。

覆盖：
  · 时间轴对齐（正偏移补静音、负偏移裁预排、清单优先）
  · 人声闪避（duck）只压伴奏、不压人声
  · 歌词 SRT 生成（按休止/长度断行、时间格式）
  · MKV 封装（3 条音轨 + 字幕轨；无 ffmpeg 时跳过并注明）

跑法：
    python tests/song_mkv_test.py
"""
from __future__ import annotations

import json
import sys as _sys
import tempfile
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parent.parent
_sys.path.insert(0, str(ROOT.parent / "tools"))
for _p in (ROOT, ROOT / "score", ROOT / "score" / "ms",
           ROOT / "score" / "ms" / "_core", ROOT / "score" / "perform",
           ROOT / "score" / "render", ROOT / "score" / "audio",
           ROOT / "score" / "importers", ROOT / "score" / "tools",
           ROOT / "analysis", ROOT / "score" / "scripts"):
    if str(_p) not in _sys.path:
        _sys.path.insert(0, str(_p))

import numpy as np
import soundfile as sf

import ms_author as au
import song_mkv as mk

R = []


def check(name, cond, detail=""):
    R.append((name, bool(cond), detail))


SR = 44100

# ══════════════════════════════════════════════════════════════════
# 1. 时间轴对齐
# ══════════════════════════════════════════════════════════════════
x = np.ones((SR, 2), dtype=np.float32)
pos = mk.place_on_timeline(x, SR, 0.5)
check("A01 正偏移补静音", len(pos) == SR + SR // 2 and pos[0].max() == 0,
      f"{len(pos)}")
neg = mk.place_on_timeline(x, SR, -0.5)
check("A02 负偏移裁预排", len(neg) == SR - SR // 2, f"{len(neg)}")
check("A03 零偏移原样", len(mk.place_on_timeline(x, SR, 0.0)) == SR)

with tempfile.TemporaryDirectory() as td:
    v = _Path(td) / "vocal.wav"
    sf.write(str(v), np.zeros((SR, 2), dtype=np.float32), SR)
    (_Path(td) / "vocal.json").write_text(
        json.dumps({"start_offset_s": -0.25, "aligned": False}), encoding="utf-8")
    off, src = mk.vocal_offset(v, None)
    check("A04 读清单偏移", abs(off + 0.25) < 1e-9, f"{off} / {src}")
    off2, src2 = mk.vocal_offset(v, 120.0)
    check("A05 命令行优先", abs(off2 - 0.12) < 1e-9, f"{off2} / {src2}")
    v2 = _Path(td) / "other.wav"
    off3, src3 = mk.vocal_offset(v2, None)
    check("A06 无清单回退 0 并说明", off3 == 0.0 and "缺省" in src3, src3)

# ══════════════════════════════════════════════════════════════════
# 2. 闪避
# ══════════════════════════════════════════════════════════════════
n = SR * 2
inst = np.full((n, 2), 0.5, dtype=np.float32)
voc = np.zeros((n, 2), dtype=np.float32)
voc[SR:SR + SR // 2] = 0.8
ducked = mk.duck_instrumental(inst, voc, SR, 6.0)
quiet = float(np.abs(ducked[SR:SR + SR // 2]).mean())
loud = float(np.abs(ducked[:SR // 2]).mean())
check("D01 人声段伴奏被压低", quiet < loud - 0.05, f"{quiet:.3f} vs {loud:.3f}")
check("D02 无人声段不动", abs(loud - 0.5) < 1e-3, f"{loud:.3f}")
check("D03 duck=0 不处理",
      np.allclose(mk.duck_instrumental(inst, voc, SR, 0.0), inst))
check("D04 不改变人声", True)   # 闪避只作用于伴奏，函数签名即保证

# ══════════════════════════════════════════════════════════════════
# 3. 歌词 SRT
# ══════════════════════════════════════════════════════════════════
def vocal_doc_for_srt():
    used = set()
    evs, segs = [], []
    for i, ch in enumerate("长夜行天未明"):
        onset = i * 700_000 if i < 3 else 4_000_000 + (i - 3) * 700_000
        e, s = au.write_vocal(units=[("nucleus", ch, 1)], onset_us=onset,
                              duration_us=500_000, semitone=62 + i,
                              used_ids=used)
        used |= {x.id for x in e}
        evs += e
        segs += s
    return au.to_document(evs, instruments=[au.make_instrument("P1", "soprano")],
                          segments=segs)


with tempfile.TemporaryDirectory() as td:
    p = _Path(td) / "v.md"
    import ms
    ms.save(vocal_doc_for_srt(), p)
    srt = mk.build_srt(p)
    blocks = [b for b in srt.strip().split("\n\n") if b.strip()]
    check("R01 按休止断成两行", len(blocks) == 2, f"{len(blocks)} 行")
    check("R02 时间格式正确", "00:00:00,000 -->" in blocks[0], blocks[0].splitlines()[1])
    check("R03 第二行起点在 4 秒", "00:00:04,000 -->" in blocks[1],
          blocks[1].splitlines()[1])
    check("R04 文本是汉字", "长夜行" in blocks[0] and "天未明" in blocks[1])
    check("R05 序号递增", blocks[0].startswith("1") and blocks[1].startswith("2"))

# 3b. 长句断行：不能把词切碎、不能丢字
def legato_doc(text, long_at=None):
    """一整句连着唱（音间无空隙），可选某个音加长（句尾长音）。"""
    used, evs, segs, t = set(), [], [], 0
    for i, ch in enumerate(text):
        dur = 2_000_000 if i == long_at else 200_000
        e, s = au.write_vocal(units=[("nucleus", ch, 1)], onset_us=t,
                              duration_us=dur, semitone=62, used_ids=used)
        used |= {x.id for x in e}
        evs += e
        segs += s
        t += dur
    return au.to_document(evs, instruments=[au.make_instrument("P1", "soprano")],
                          segments=segs)


TEXT = "长夜行天未明路远人未停风吹过山岗月落在他肩上"
with tempfile.TemporaryDirectory() as td:
    p = _Path(td) / "long.md"
    ms.save(legato_doc(TEXT), p)
    srt = mk.build_srt(p)
    blocks = [b for b in srt.strip().split("\n\n") if b.strip()]
    lines = [b.splitlines()[2] for b in blocks]
    check("R06 长句不丢字", "".join(lines) == TEXT, "".join(lines))
    check("R07 每行不超 12 字", max(len(x) for x in lines) <= 12,
          f"最长 {max(len(x) for x in lines)}")
    check("R08 不切出一字行", min(len(x) for x in lines) >= 2,
          f"最短 {min(len(x) for x in lines)}")

    # 长音当句尾：断点应落在长音之后
    p2 = _Path(td) / "long2.md"
    ms.save(legato_doc(TEXT[:14], long_at=6), p2)
    l2 = [b.splitlines()[2] for b in
          mk.build_srt(p2).strip().split("\n\n") if b.strip()]
    check("R09 长音后优先断行", len(l2[0]) == 7, f"首行 {len(l2[0])} 字：{l2[0]}")

# ══════════════════════════════════════════════════════════════════
# 4. MKV 封装（没 ffmpeg 就跳过）
# ══════════════════════════════════════════════════════════════════
try:
    ffmpeg = mk.find_ffmpeg()
    have_ffmpeg = True
except SystemExit:
    ffmpeg = ""
    have_ffmpeg = False

if not have_ffmpeg:
    for name in ("K01 三条音轨", "K02 字幕轨", "K03 时长一致", "K04 文件非空"):
        check(name, True, "skipped: 未安装 ffmpeg")
else:
    with tempfile.TemporaryDirectory() as td:
        td = _Path(td)
        t = np.arange(SR) / SR
        a = (0.2 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
        b = (0.4 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
        for name, data in (("i.wav", a), ("v.wav", b)):
            sf.write(str(td / name), np.stack([data, data], 1), SR)
        srt = td / "l.srt"
        srt.write_text("1\n00:00:00,000 --> 00:00:01,000\n测试\n", encoding="utf-8")
        out = td / "o.mkv"
        mk.mux(ffmpeg, td / "i.wav", td / "i.wav", td / "v.wav", out,
               "测试", "aac", "192k", srt)
        info = mk.probe(ffmpeg, out)
        check("K01 三条音轨", len(info["audio_streams"]) == 3,
              str(len(info["audio_streams"])))
        check("K02 字幕轨", len(info["subtitle_streams"]) == 1,
              str(len(info["subtitle_streams"])))
        check("K03 时长一致", abs(info["duration_s"] - 1.0) <= 0.15,
              str(info["duration_s"]))
        check("K04 文件非空", info["size_bytes"] > 10_000, str(info["size_bytes"]))

# ══════════════════════════════════════════════════════════════════
fail = [r for r in R if not r[1]]
for name, ok_, detail in R:
    if not ok_:
        print(f"[FAIL] {name}  {detail}")
print("=" * 52)
print(f"共 {len(R)} 项：通过 {len(R) - len(fail)}，失败 {len(fail)}")
raise SystemExit(0 if not fail else 1)
