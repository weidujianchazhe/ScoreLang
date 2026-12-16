# -*- coding: utf-8 -*-
"""导出声乐引导 MIDI（音符 + 歌词），给 Synthesizer V / 其他歌声引擎用。

为什么需要它
------------
  工程内没有可靠的自动人声渲染通道；Synthesizer V 这类引擎音质最好，
  但它的工程格式不公开。**MIDI + 歌词**是双方都能读的交换格式：

      MS 曲谱 → 声乐引导 MIDI（FF05 歌词）→ SynthV 导入 → 选声库 → 导出 WAV
                                                             │
                                            song_mkv.py 封装 ◀┘

  SynthV 只认 **Lyric（FF05）** 元事件；写成 Text（FF01）它不会显示歌词。

约定
----
  · 一个音一个音节；拖腔（同 binding 的后续音）歌词写 `-`，SynthV 会延续上一个字；
  · 音高重叠会被截到下一个音起点（单声部引擎不能有叠音）；
  · 汉字按 UTF-8 写入；若引擎只认本地编码，用 `--encoding gbk`。

用法
----
    python tools/vocal_guide_midi.py song.md -o out/vocal_guide.mid --bpm 96
    python tools/vocal_guide_midi.py song.md -o out/v.mid --lyrics lyrics.txt
    python tools/vocal_guide_midi.py song.md -o out/v.mid --with-accompaniment
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "score-model"
for _d in (ROOT, ROOT / "ms/_core", ROOT / "score" / "perform", ROOT / "score" / "render"):
    if str(_d) not in sys.path:
        sys.path.insert(0, str(_d))

PPQ = 480


# ══════════════════════════════════════════════════════════════════
# MIDI 基础写入
# ══════════════════════════════════════════════════════════════════

def varlen(n: int) -> bytes:
    if n < 0:
        raise ValueError("delta 不能为负")
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    return bytes(reversed(out))


def meta(kind: int, payload: bytes) -> bytes:
    return bytes([0xFF, kind]) + varlen(len(payload)) + payload


def track_chunk(events: list[tuple[int, bytes]]) -> bytes:
    events = sorted(events, key=lambda x: x[0])
    body, prev = bytearray(), 0
    for tick, payload in events:
        body += varlen(max(0, tick - prev)) + payload
        prev = max(prev, tick)
    body += varlen(0) + meta(0x2F, b"")
    assert len(body) < 2**32
    return b"MTrk" + len(body).to_bytes(4, "big") + bytes(body)


def header(ntrks: int) -> bytes:
    body = (1).to_bytes(2, "big") + ntrks.to_bytes(2, "big") + PPQ.to_bytes(2, "big")
    return b"MThd" + (6).to_bytes(4, "big") + body


def tick_of(us: int, time_base_us: float) -> int:
    return int(round(us / time_base_us * PPQ))


# ══════════════════════════════════════════════════════════════════
# 取音符与歌词
# ══════════════════════════════════════════════════════════════════

def collect(doc, inst_id: int | None, lyrics: list[str] | None):
    by_event: dict = {}
    for s in doc.segments:
        if s.event_id and s.text:
            by_event.setdefault(s.event_id, []).append(s)
    for rows in by_event.values():
        rows.sort(key=lambda r: r.index)

    if inst_id is None:
        voice_ids = [i + 1 for i, ins in enumerate(doc.instruments)
                     if ins.type in ("soprano", "alto", "tenor", "bass", "child",
                                     "voice_hum", "vocal", "voice")]
        if not voice_ids and by_event:
            voice_ids = sorted({e.instrument_id for e in doc.events
                                if e.id in by_event})
        inst_id = voice_ids[0] if voice_ids else None

    evs = [e for e in sorted(doc.events, key=lambda x: (x.onset_us, x.id))
           if e.instrument_id == inst_id]
    if not evs:
        return [], []

    items = []
    prev_bind = None
    prev_text = ""
    for i, e in enumerate(evs):
        rows = by_event.get(e.id)
        if lyrics is not None:
            text = lyrics[i] if i < len(lyrics) else ""
        elif rows:
            text = "".join(r.text for r in rows)
            bind = rows[0].binding_id or rows[0].structure_id
            # 只有"文本是上一音节的后缀"才算拖腔。旧数据常把整首歌塞进一个
            # binding；照 binding 一律写 `-` 会让整首歌词只剩第一个字。
            is_melisma = (prev_bind is not None and bind == prev_bind and
                          (text == prev_text or (prev_text and prev_text.endswith(text))))
            if is_melisma:
                text = "-"                     # 拖腔：延续上一个字
            else:
                prev_text = text
            prev_bind = bind
        else:
            text = "a"                         # 无词的声乐轨按元音唱
        items.append({"event": e, "text": text})

    # 单声部：把前一个音的尾巴截到后一个音起点
    for cur, nxt in zip(items, items[1:]):
        e = cur["event"]
        end = e.release_us if e.release_us is not None else e.onset_us
        if end > nxt["event"].onset_us:
            cur["end_us"] = int(nxt["event"].onset_us)
        else:
            cur["end_us"] = int(end)
    if items:
        last = items[-1]["event"]
        items[-1]["end_us"] = int(last.release_us if last.release_us is not None
                                  else last.onset_us)
    return items, evs


# ══════════════════════════════════════════════════════════════════
# 组装
# ══════════════════════════════════════════════════════════════════

def build(doc, *, bpm: float, inst_id: int | None = None,
          lyrics: list[str] | None = None, encoding: str = "utf-8",
          with_accompaniment: bool = False, title: str = "Vocal") -> tuple[bytes, list]:
    time_base_us = 60_000_000.0 / float(bpm)
    items, evs = collect(doc, inst_id, lyrics)

    # ① 指挥轨
    cond = [
        (0, meta(0x03, title.encode(encoding, "replace"))),
        (0, meta(0x51, int(round(time_base_us)).to_bytes(3, "big"))),
        (0, meta(0x58, bytes([4, 2, 24, 8]))),
    ]

    # ② 声乐轨
    voc = [(0, meta(0x03, "Vocal".encode(encoding, "replace"))),
           (0, bytes([0xC0, 0]))]
    for it in items:
        e, text = it["event"], it["text"]
        on, off = tick_of(e.onset_us, time_base_us), tick_of(it["end_us"], time_base_us)
        if off <= on:
            off = on + 1
        voc.append((on, meta(0x05, text.encode(encoding, "replace"))))
        vel = 80 if not e.dynamics.permille else max(
            1, min(127, int(round(e.dynamics.permille * 64 / 1000))))
        voc.append((on, bytes([0x90, max(0, min(127, e.pitch.semitone)), vel])))
        voc.append((off, bytes([0x80, max(0, min(127, e.pitch.semitone)), 64])))

    tracks = [track_chunk(cond), track_chunk(voc)]

    # ③ 可选伴奏参考轨（导入时只勾声乐轨即可）
    if with_accompaniment:
        acc = [(0, meta(0x03, "Accompaniment".encode(encoding, "replace")))]
        for i, ins in enumerate(doc.instruments, start=1):
            prog = None
            try:
                import ms_instruments
                prog = ms_instruments.resolve(ins.type, ins.subtype).get("program")
            except Exception:
                pass
            if prog is not None:
                acc.append((0, bytes([0xC0 + min(i - 1, 15), int(prog) & 0x7F])))
        for e in doc.events:
            if e.instrument_id == inst_id:
                continue
            ch = 0x90 + min(e.instrument_id - 1, 15)
            on = tick_of(e.onset_us, time_base_us)
            off = tick_of(e.release_us if e.release_us is not None else e.onset_us,
                          time_base_us)
            vel = 64 if e.dynamics.permille is None else max(
                1, min(127, int(round(e.dynamics.permille * 64 / 1000))))
            note = max(0, min(127, e.pitch.semitone))
            acc.append((on, bytes([ch, note, vel])))
            acc.append((max(off, on + 1), bytes([ch - 0x10, note, 64])))
        tracks.append(track_chunk(acc))

    return header(len(tracks)) + b"".join(tracks), items


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="声乐引导 MIDI（音符 + FF05 歌词）")
    ap.add_argument("score")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--bpm", type=float, default=120.0)
    ap.add_argument("--inst", type=int, default=None, help="声乐轨乐器 id（默认第一个声乐乐器）")
    ap.add_argument("--lyrics", help="歌词文件：一行一个音节，覆盖曲谱文本")
    ap.add_argument("--encoding", default="utf-8", choices=("utf-8", "gbk"),
                    help="歌词文本编码（SynthV 一般用 utf-8；老工具可能要 gbk）")
    ap.add_argument("--with-accompaniment", action="store_true",
                    help="附带伴奏轨（导入时只勾声乐轨）")
    ap.add_argument("--title", default="Vocal")
    args = ap.parse_args(argv)

    import ms
    doc = ms.load(Path(args.score))
    lyrics = None
    if args.lyrics:
        lyrics = [ln.strip() for ln in
                  Path(args.lyrics).read_text(encoding="utf-8").splitlines()]
    blob, items = build(doc, bpm=args.bpm, inst_id=args.inst, lyrics=lyrics,
                        encoding=args.encoding,
                        with_accompaniment=args.with_accompaniment,
                        title=args.title)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(blob)

    text = "".join("·" if it["text"] == "-" else it["text"] for it in items)
    out.with_suffix(".json").write_text(json.dumps({
        "score": str(Path(args.score).resolve()),
        "bpm": args.bpm,
        "notes": len(items),
        "lyrics": [it["text"] for it in items],
        "text": text,
        "encoding": args.encoding,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"声乐引导 MIDI：{len(items)} 音 → {out} ({out.stat().st_size} 字节)")
    print(f"歌词：{text[:60]}{'…' if len(text) > 60 else ''}")
    print("下一步：SynthV → 文件 → 导入音轨，只勾声乐轨；选声库后导出 WAV，"
          "再用 song_mkv.py 封装。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
