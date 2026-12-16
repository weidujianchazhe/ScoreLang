# -*- coding: utf-8 -*-
"""分轨混音 + MKV 封装：伴奏 WAV + 人声 WAV → 一条混音 + 两条独立音轨。

为什么用 MKV 而不是直接压 MP3
------------------------------
  · 一个文件里放三条音轨：混音（默认）/ 伴奏 / 人声；播放器里可切换、可关人声；
  · 人声与伴奏是非破坏性分轨，返工只换一条，不用重新混；
  · 可以挂歌词字幕轨（SRT），播放器跟随显示。

时间基准（最容易错的地方）
--------------------------
  人声必须与伴奏共用同一条绝对时间轴。DiffSinger 默认输出从 −0.5s 起算
  （句首给声母留的预排），直接把 WAV 从 0 秒贴上会**整体晚 500ms**。
  正确做法：`ds_render.py --align-zero`，或在本工具用 `--vocal-offset-ms`
  显式声明"人声样本 0 在伴奏时间轴上的位置"（可为负）。

用法
----
    python tools/song_mkv.py --instrumental inst.wav --vocal vocal.wav \\
        --score song.md -o out/song.mkv --title "歌名"

    # 人声比伴奏晚 120ms（外部引擎导出常见）
    python tools/song_mkv.py -i inst.wav -v vocal.wav -o out/song.mkv --vocal-offset-ms 120

    # 只要文件命令，不执行
    python tools/song_mkv.py ... --dry-run

产物
----
    <out>.mkv              三条音轨（+可选字幕）
    <out>.mix.wav          混音（母带后）
    <out>.instrumental.wav 伴奏（同一增益）
    <out>.vocal.wav        人声（同一增益）
    <out>.srt              歌词字幕（给了 --score 时）
    <out>.mux.json         校验报告
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent / "score-model"
for _d in (ROOT, ROOT / "ms/_core", ROOT / "perform", ROOT / "render"):
    if str(_d) not in sys.path:
        sys.path.insert(0, str(_d))

SRC_SR = 44100


# ══════════════════════════════════════════════════════════════════
# 1. ffmpeg
# ══════════════════════════════════════════════════════════════════

def find_ffmpeg() -> str:
    env = os.environ.get("FFMPEG")
    if env and Path(env).is_file():
        return env
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        raise SystemExit(
            "找不到 ffmpeg。任选其一：\n"
            "  · pip install imageio-ffmpeg\n"
            "  · 设置环境变量 FFMPEG=<ffmpeg.exe 路径>\n"
            "  · 把 ffmpeg 放进 PATH")


# ══════════════════════════════════════════════════════════════════
# 2. 读写与对齐
# ══════════════════════════════════════════════════════════════════

def read_audio(path: Path) -> tuple[np.ndarray, int]:
    data, sr = sf.read(str(path), dtype="float32", always_2d=True)
    if data.shape[1] == 1:
        data = np.repeat(data, 2, axis=1)
    if data.shape[1] > 2:
        data = data[:, :2]
    return data, int(sr)


def write_audio(path: Path, data: np.ndarray, sr: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(path), np.clip(data, -1.0, 1.0), sr, subtype="PCM_16")


def place_on_timeline(data: np.ndarray, sr: int, offset_s: float) -> np.ndarray:
    """把一条音频放到绝对时间轴上：`offset_s` = 样本 0 所在的位置（可为负）。"""
    if abs(offset_s) < 1e-9:
        return data
    n = int(round(offset_s * sr))
    if n >= 0:
        return np.concatenate([np.zeros((n, data.shape[1]), dtype=np.float32), data])
    cut = min(-n, len(data))
    return data[cut:]


def vocal_offset(vocal: Path, explicit_ms: float | None) -> tuple[float, str]:
    """人声时间偏移：命令行 > 清单 > 0（并警告）。"""
    if explicit_ms is not None:
        return explicit_ms / 1000.0, "命令行"
    for cand in (vocal.with_suffix(".json"),
                 vocal.with_name(vocal.stem + ".manifest.json")):
        if cand.is_file():
            try:
                blob = json.loads(cand.read_text(encoding="utf-8"))
                if "start_offset_s" in blob:
                    return float(blob["start_offset_s"]), f"清单 {cand.name}"
            except Exception:
                pass
    return 0.0, "缺省 0（未找到时间清单）"


# ══════════════════════════════════════════════════════════════════
# 3. 混音
# ══════════════════════════════════════════════════════════════════

def _smooth_envelope(mono: np.ndarray, sr: int, win_ms: float = 50.0) -> np.ndarray:
    win = max(1, int(sr * win_ms / 1000.0))
    kernel = np.ones(win, dtype=np.float32) / win
    return np.convolve(mono, kernel, mode="same")


def duck_instrumental(inst: np.ndarray, vocal: np.ndarray, sr: int,
                      duck_db: float) -> np.ndarray:
    """人声响时把伴奏压一点（简单的包络跟随，不是sidechain压缩器）。"""
    if duck_db <= 0:
        return inst
    env = _smooth_envelope(np.abs(vocal).max(axis=1), sr)
    peak = float(env.max())
    if peak <= 1e-6:
        return inst
    depth = 1.0 - 10.0 ** (-duck_db / 20.0)
    gain = 1.0 - depth * (env / peak)
    return inst * gain[:, None]


def active_rms(x: np.ndarray, sr: int, frame_ms: float = 50.0,
               floor_db: float = -25.0) -> float:
    """只统计"有声音"的帧，避免把长休止算进人声电平。"""
    mono = np.abs(x).max(axis=1)
    win = max(1, int(sr * frame_ms / 1000.0))
    n = len(mono) // win
    if n <= 0:
        return 0.0
    frames = mono[:n * win].reshape(n, win).astype(np.float64)
    r = np.sqrt((frames ** 2).mean(axis=1))
    peak = float(r.max())
    if peak <= 1e-9:
        return 0.0
    mask = r >= peak * (10.0 ** (floor_db / 20.0))
    return float(np.sqrt((r[mask] ** 2).mean()))


def auto_vocal_gain(inst: np.ndarray, vocal: np.ndarray, sr: int,
                    lead_db: float) -> tuple[float, dict]:
    """让人声在"有声帧"上比伴奏高 `lead_db`，而不是让用户猜一个 dB。"""
    vi = active_rms(vocal, sr)
    ii = active_rms(inst, sr)
    if vi <= 1e-9 or ii <= 1e-9:
        return 0.0, {"vocal_rms": vi, "inst_rms": ii, "applied": False}
    gain = lead_db + 20.0 * np.log10(ii / vi)
    gain = float(max(-12.0, min(18.0, gain)))
    return gain, {"vocal_rms": round(vi, 5), "inst_rms": round(ii, 5),
                  "applied": True}


def measure_loudness(ffmpeg: str, path: Path) -> dict:
    """用 ffmpeg loudnorm 读输入响度与真峰值（不改变音频）。"""
    cmd = [ffmpeg, "-hide_banner", "-nostats", "-i", str(path),
           "-af", "loudnorm=I=-14:TP=-1:print_format=json", "-f", "null", "-"]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                         errors="replace")
    text = res.stderr or ""
    m = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", text, flags=re.S)
    if not m:
        return {"ok": False, "error": text[-300:]}
    blob = json.loads(m[-1])
    return {"ok": True,
            "input_i": float(blob["input_i"]),
            "input_tp": float(blob["input_tp"]),
            "input_lra": float(blob.get("input_lra", 0)),
            "input_thresh": float(blob.get("input_thresh", 0))}


# ══════════════════════════════════════════════════════════════════
# 4. 歌词字幕
# ══════════════════════════════════════════════════════════════════

def _srt_time(us: int) -> str:
    ms = int(round(us / 1000.0))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _chars(group: list) -> int:
    return sum(len(x["text"]) for x in group)


def _best_break(group: list, max_chars: int) -> int:
    """长度超限时挑一个「最像换气点」的位置：先看音间空隙，再看前一音是否长音（句尾）。

    早先的写法是「凑够 12 字就硬切」，会把词切开（「那一晚我独 / 自哼着」）。
    """
    best_k, best_key = 1, None
    for k in range(1, len(group)):
        if _chars(group[:k]) > max_chars:
            break
        gap = group[k]["start"] - group[k - 1]["end"]
        dur = group[k - 1]["end"] - group[k - 1]["start"]
        key = (gap, dur, k)      # 平手时「能塞多满塞多满」，别切出两字一行
        if best_key is None or key > best_key:
            best_k, best_key = k, key
    return best_k


def build_srt(score: Path, max_chars: int = 12, gap_us: int = 1_200_000) -> str:
    """从「## 人声段」把音节按休止/长度切成一行行歌词。"""
    import ms
    doc = ms.load(score)
    by_event: dict = {}
    for s in doc.segments:
        if s.event_id and s.text:
            by_event.setdefault(s.event_id, []).append(s)
    items = []
    for e in sorted(doc.events, key=lambda x: (x.onset_us, x.id)):
        rows = by_event.get(e.id)
        if not rows:
            continue
        rows.sort(key=lambda r: r.index)
        items.append({"text": "".join(r.text for r in rows),
                      "start": int(e.onset_us),
                      "end": int(e.release_us or e.onset_us)})

    # ① 先按长休止切成乐句；② 再把超长乐句在「最像换气」的位置断开
    phrases, cur = [], []
    for it in items:
        if cur and it["start"] - cur[-1]["end"] > gap_us:
            phrases.append(cur)
            cur = []
        cur.append(it)
    if cur:
        phrases.append(cur)

    lines: list = []
    for ph in phrases:
        while _chars(ph) > max_chars:
            k = _best_break(ph, max_chars)
            lines.append(ph[:k])
            ph = ph[k:]
        if ph:
            lines.append(ph)

    out = []
    for i, group in enumerate(lines, 1):
        start = group[0]["start"]
        end = max(group[-1]["end"], start + 400_000)
        if end - start > 8_000_000:          # 长音别把字幕挂太久
            end = start + 8_000_000
        text = "".join(x["text"] for x in group)
        out.append(f"{i}\n{_srt_time(start)} --> {_srt_time(end)}\n{text}\n")
    return "\n".join(out)


# ══════════════════════════════════════════════════════════════════
# 5. 封装与校验
# ══════════════════════════════════════════════════════════════════

def mux(ffmpeg: str, mix: Path, inst: Path, vocal: Path,
        out: Path, title: str, codec: str, bitrate: str,
        srt: Path | None) -> list[str]:
    cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
           "-i", str(mix), "-i", str(inst), "-i", str(vocal)]
    if srt:
        cmd += ["-i", str(srt)]
    cmd += ["-map", "0:a:0", "-map", "1:a:0", "-map", "2:a:0"]
    if srt:
        cmd += ["-map", "3:s:0"]
    if codec == "flac":
        cmd += ["-c:a", "flac", "-compression_level", "5"]
    elif codec == "pcm":
        cmd += ["-c:a", "pcm_s16le"]
    else:
        cmd += ["-c:a", "aac", "-b:a", bitrate]
    if srt:
        cmd += ["-c:s", "srt"]
    cmd += [
        "-metadata", f"title={title}",
        "-metadata", "artist=ScoreLang",
        "-metadata:s:a:0", "title=混音", "-metadata:s:a:0", "language=zho",
        "-metadata:s:a:1", "title=伴奏", "-metadata:s:a:1", "language=zho",
        "-metadata:s:a:2", "title=人声", "-metadata:s:a:2", "language=zho",
        "-disposition:a:0", "default", "-disposition:a:1", "0",
        "-disposition:a:2", "0",
    ]
    if srt:
        cmd += ["-metadata:s:s:0", "title=歌词", "-metadata:s:s:0", "language=zho",
                "-disposition:s:0", "0"]
    cmd += [str(out)]
    subprocess.run(cmd, check=True)
    return cmd


def probe(ffmpeg: str, path: Path) -> dict:
    path = Path(path)
    res = subprocess.run([ffmpeg, "-hide_banner", "-i", str(path)],
                         capture_output=True, text=True, encoding="utf-8",
                         errors="replace")
    text = res.stderr or ""
    dur = 0.0
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", text)
    if m:
        dur = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    audio, subs = [], []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("Stream #") and "Audio:" in s:
            audio.append(s)
        elif s.startswith("Stream #") and "Subtitle:" in s:
            subs.append(s)
    return {"duration_s": round(dur, 3), "audio_streams": audio,
            "subtitle_streams": subs, "size_bytes": path.stat().st_size}


# ══════════════════════════════════════════════════════════════════
# 6. CLI
# ══════════════════════════════════════════════════════════════════

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="分轨混音 + MKV 封装（混音/伴奏/人声）")
    ap.add_argument("-i", "--instrumental", required=True, help="伴奏 WAV")
    ap.add_argument("-v", "--vocal", required=True, help="人声 WAV")
    ap.add_argument("-o", "--out", required=True, help="输出 .mkv")
    ap.add_argument("--score", help="曲谱 .md（生成歌词字幕）")
    ap.add_argument("--srt", help="已有 SRT（优先于 --score）")
    ap.add_argument("--no-subs", action="store_true", help="不要字幕轨")
    ap.add_argument("--title", default="", help="标题（默认取输出文件名）")
    ap.add_argument("--vocal-offset-ms", type=float, default=None,
                    help="人声样本 0 在伴奏时间轴上的位置（可负）；默认读清单")
    ap.add_argument("--vocal-gain-db", type=float, default=None,
                    help="人声增益（给了就关掉自动匹配）")
    ap.add_argument("--auto-vocal-gain", action=argparse.BooleanOptionalAction,
                    default=True, help="按有声帧自动把人声抬到伴奏之上（默认开）")
    ap.add_argument("--vocal-lead-db", type=float, default=2.0,
                    help="自动匹配时人声比伴奏高多少 dB")
    ap.add_argument("--duck-db", type=float, default=3.0,
                    help="人声出现时伴奏下压的深度（0=不压）")
    ap.add_argument("--target-tp", type=float, default=-1.0, help="真峰值 dBFS")
    ap.add_argument("--target-lufs", type=float, default=-14.0)
    ap.add_argument("--codec", default="aac", choices=("aac", "flac", "pcm"))
    ap.add_argument("--bitrate", default="256k")
    ap.add_argument("--dry-run", action="store_true", help="只打印命令")
    args = ap.parse_args(argv)

    inst_p, voc_p, out_p = Path(args.instrumental), Path(args.vocal), Path(args.out)
    for p in (inst_p, voc_p):
        if not p.is_file():
            print(f"找不到音频：{p}", file=sys.stderr)
            return 1
    ffmpeg = find_ffmpeg()

    inst, sr_i = read_audio(inst_p)
    voc, sr_v = read_audio(voc_p)
    if sr_i != sr_v:
        print(f"采样率不一致：伴奏 {sr_i} / 人声 {sr_v}；请先统一到同一采样率。",
              file=sys.stderr)
        return 1
    sr = sr_i

    offset_s, offset_src = vocal_offset(voc_p, args.vocal_offset_ms)
    voc = place_on_timeline(voc, sr, offset_s)

    if args.vocal_gain_db is not None:
        vg_db, vg_src, vg_stat = float(args.vocal_gain_db), "命令行", {}
    elif args.auto_vocal_gain:
        vg_db, vg_stat = auto_vocal_gain(inst, voc, sr, args.vocal_lead_db)
        # 人声常有大起音/气口，按 RMS 抬 12dB 会把峰值顶穿。留 0.85 的余量，
        # 剩下的交给母带统一归一；宁可整体响度低一点，也不要削波。
        peak = float(np.abs(voc).max()) if len(voc) else 0.0
        if peak > 1e-9:
            cap = 20.0 * np.log10(0.85 / peak)
            if vg_db > cap:
                vg_stat["capped_from"] = round(vg_db, 2)
                vg_db = float(cap)
        vg_src = "自动匹配（峰值受限）" if vg_stat.get("capped_from") else "自动匹配"
    else:
        vg_db, vg_src, vg_stat = 0.0, "关闭", {}
    voc = voc * (10.0 ** (vg_db / 20.0))

    n = max(len(inst), len(voc))
    inst = np.pad(inst, ((0, n - len(inst)), (0, 0)))
    voc = np.pad(voc, ((0, n - len(voc)), (0, 0)))

    inst_ducked = duck_instrumental(inst, voc, sr, args.duck_db)
    mix = inst_ducked + voc

    out_p.parent.mkdir(parents=True, exist_ok=True)
    stem = out_p.with_suffix("")
    raw_mix = stem.with_name(stem.name + ".raw.wav")

    # 先把峰值压到 0.9 以下再写临时文件：否则 raw 会被削平，
    # loudnorm 测到的是"已经削过的"响度与真峰值，后面怎么补偿都救不回。
    peak = float(np.abs(mix).max()) if len(mix) else 0.0
    pre = (0.9 / peak) if peak > 0.9 else 1.0
    write_audio(raw_mix, mix * pre, sr)

    loud = measure_loudness(ffmpeg, raw_mix)
    gain_db = 0.0
    if loud.get("ok"):
        gain_db = min(args.target_lufs - loud["input_i"],
                      args.target_tp - loud["input_tp"])
    pre_db = 20.0 * np.log10(pre) if pre < 1.0 else 0.0
    total_db = pre_db + gain_db
    gain = 10.0 ** (total_db / 20.0)
    mix_m, inst_m, voc_m = mix * gain, inst_ducked * gain, voc * gain

    mix_p = stem.with_name(stem.name + ".mix.wav")
    inst_out = stem.with_name(stem.name + ".instrumental.wav")
    voc_out = stem.with_name(stem.name + ".vocal.wav")
    write_audio(mix_p, mix_m, sr)
    write_audio(inst_out, inst_m, sr)
    write_audio(voc_out, voc_m, sr)

    srt_p = None
    if not args.no_subs:
        if args.srt:
            srt_p = Path(args.srt)
        elif args.score:
            srt_p = stem.with_name(stem.name + ".srt")
            srt_p.write_text(build_srt(Path(args.score)), encoding="utf-8")

    title = args.title or out_p.stem
    if args.dry_run:
        cmd = mux(ffmpeg, mix_p, inst_out, voc_out, out_p, title,
                  args.codec, args.bitrate, srt_p)
        print(" ".join(f'"{c}"' if " " in c else c for c in cmd))
        return 0

    mux(ffmpeg, mix_p, inst_out, voc_out, out_p, title, args.codec,
        args.bitrate, srt_p)
    info = probe(ffmpeg, out_p)
    raw_mix.unlink(missing_ok=True)

    report = {
        "output": str(out_p),
        "title": title,
        "codec": args.codec,
        "sample_rate": sr,
        "duration_s": round(n / sr, 3),
        "vocal_offset_ms": round(offset_s * 1000, 1),
        "vocal_offset_source": offset_src,
        "vocal_gain_db": round(vg_db, 2),
        "vocal_gain_source": vg_src,
        "vocal_level": vg_stat,
        "duck_db": args.duck_db,
        "master_gain_db": round(total_db, 2),
        "loudness_before": loud,
        "audio_tracks": ["混音", "伴奏", "人声"],
        "subtitle": str(srt_p) if srt_p else None,
        "probe": info,
    }
    (stem.with_name(stem.name + ".mux.json")).write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"输出：{out_p}  ({info['size_bytes'] / 1e6:.1f} MB)")
    print(f"时长：{info['duration_s']:.2f}s；音轨 {len(info['audio_streams'])} 条；"
          f"字幕 {len(info['subtitle_streams'])} 条")
    print(f"人声偏移：{offset_s * 1000:+.1f} ms（{offset_src}）；"
          f"人声增益 {vg_db:+.2f} dB（{vg_src}）")
    print(f"母带增益：{total_db:+.2f} dB（输入 {loud.get('input_i', '?')} LUFS / "
          f"{loud.get('input_tp', '?')} dBTP）")
    for s in info["audio_streams"]:
        print("  " + s.split(":", 1)[-1].strip()[:90])
    if len(info["audio_streams"]) != 3:
        print("⚠️ 音轨数不是 3，请检查封装", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
