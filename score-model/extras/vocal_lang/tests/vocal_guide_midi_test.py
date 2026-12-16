# -*- coding: utf-8 -*-
"""声乐引导 MIDI（FF05 歌词）测试。

覆盖：
  · 一个音一个音节 / 拖腔写 `-` / 旧 binding 不误判拖腔
  · 无词声乐轨写元音 `a`
  · 重叠音符被截到下一个音起点（单声部引擎不能叠音）
  · 歌词文件覆盖、UTF-8 与 GBK 编码
  · MIDI 结构：Format 1、轨道数、速度元事件、歌词数量
"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parent.parent
for _p in (ROOT, ROOT.parent / "tools", *(ROOT / _d for _d in
                                      ("ms/_core", "perform", "render"))):
    if str(_p) not in _sys.path:
        _sys.path.insert(0, str(_p))

import ms_author as au
import vocal_guide_midi as vg

R = []


def check(name, cond, detail=""):
    R.append((name, bool(cond), detail))


def parse_lyrics(data: bytes, enc: str = "utf-8") -> list[str]:
    out, i = [], 0
    while True:
        j = data.find(b"\xff\x05", i)
        if j < 0:
            break
        k, ln = j + 2, 0
        while data[k] & 0x80:
            ln = (ln << 7) | (data[k] & 0x7F)
            k += 1
        ln = (ln << 7) | data[k]
        k += 1
        out.append(data[k:k + ln].decode(enc, "replace"))
        i = k + ln
    return out


def vocal_doc(notes, melisma=False, overlap=False):
    """notes = [(拼音或汉字, onset_us, dur_us, semitone)]"""
    used = set()
    evs, segs = [], []
    bind = None
    for i, (text, onset, dur, semi) in enumerate(notes):
        units = ([("nucleus", text, 1)] if len(text) == 1
                 else au.vocal_units(text, 1))
        use = units if not (melisma and i > 0) else [
            u for u in units if u[0] != "initial"]
        e, s = au.write_vocal(units=use, onset_us=onset, duration_us=dur,
                              semitone=semi, binding=bind if i > 0 else None,
                              used_ids=used)
        used |= {x.id for x in e}
        evs += e
        segs += s
        bind = s[0].binding_id
    return au.to_document(evs, instruments=[au.make_instrument("P1", "soprano")],
                          segments=segs)


doc = vocal_doc([("长", 0, 500_000, 62), ("夜", 500_000, 500_000, 64),
                 ("行", 1_000_000, 500_000, 65)])
blob, items = vg.build(doc, bpm=120)
lyr = parse_lyrics(blob)
check("G01 Format 1", blob[8:10] == b"\x00\x01", blob[8:10].hex())
check("G02 两轨（指挥+声乐）", int.from_bytes(blob[10:12], "big") == 2)
check("G03 歌词数 = 音符数", len(lyr) == 3, str(lyr))
check("G04 一音一字", lyr == ["长", "夜", "行"], str(lyr))
check("G05 速度元事件存在", blob.count(b"\xff\x51") == 1)
check("G06 120BPM = 500000µs", b"\x07\xa1\x20" in blob, "3 字节 500000")

# 拖腔：同一个 binding 的第二音写 `-`
mel = vocal_doc([("chang", 0, 500_000, 62), ("chang", 500_000, 500_000, 64)],
                melisma=True)
blob2, _ = vg.build(mel, bpm=120)
lyr2 = parse_lyrics(blob2)
check("G07 拖腔写 -", lyr2[0] == "chang" and lyr2[1] == "-", str(lyr2))

# 同 binding 但不同字（旧数据）不能被当成拖腔
legacy = vocal_doc([("啊", 0, 500_000, 62), ("翻", 500_000, 500_000, 64)],
                   melisma=True)
blob3, _ = vg.build(legacy, bpm=120)
lyr3 = parse_lyrics(blob3)
check("G08 旧 binding 不同字仍各唱各的", lyr3 == ["啊", "翻"], str(lyr3))

# 无词：写 a
hum = au.to_document(au.write_note(onset_us=0, duration_us=500_000,
                                   semitone=64, level="mp"),
                     instruments=[au.make_instrument("P1", "soprano")])
blob4, _ = vg.build(hum, bpm=120)
check("G09 无词写 a", parse_lyrics(blob4) == ["a"], str(parse_lyrics(blob4)))

# 重叠音符：第一音尾被截到第二音起点
ov = vocal_doc([("长", 0, 800_000, 62), ("夜", 500_000, 500_000, 64)])
blob5, items5 = vg.build(ov, bpm=120)
check("G10 重叠被截断", items5[0]["end_us"] == 500_000,
      str(items5[0]["end_us"]))

# 歌词文件覆盖
blob6, _ = vg.build(doc, bpm=120, lyrics=["一", "二", "三"])
check("G11 歌词文件覆盖", parse_lyrics(blob6) == ["一", "二", "三"],
      str(parse_lyrics(blob6)))

# GBK 编码
blob7, _ = vg.build(doc, bpm=120, encoding="gbk")
check("G12 GBK 可解码", parse_lyrics(blob7, "gbk") == ["长", "夜", "行"],
      str(parse_lyrics(blob7, "gbk")))

# 伴奏轨
blob8, _ = vg.build(doc, bpm=120, with_accompaniment=True)
check("G13 带伴奏为三轨", int.from_bytes(blob8[10:12], "big") == 3)

# 拍号
check("G14 4/4 拍号", b"\xff\x58\x04\x04\x02\x18\x08" in blob)

fail = [r for r in R if not r[1]]
for name, ok_, detail in R:
    if not ok_:
        print(f"[FAIL] {name}  {detail}")
print("=" * 52)
print(f"共 {len(R)} 项：通过 {len(R) - len(fail)}，失败 {len(fail)}")
raise SystemExit(0 if not fail else 1)
