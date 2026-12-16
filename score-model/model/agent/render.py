# -*- coding: utf-8 -*-
"""生成结果 → MS → 渲染/交付。"""
from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
for _p in (_ROOT, _ROOT / "model", _ROOT / "analysis",
           _ROOT / "score", _ROOT / "score" / "ms",
           _ROOT / "score" / "ms" / "_core", _ROOT / "score" / "perform",
           _ROOT / "score" / "render", _ROOT / "score" / "audio"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import os
import subprocess
import tokenizer


def render_wav_sfizz(midi_path, wav_path, *, sfz=None, exe=None) -> dict:
    """用 sfizz_render 把 MIDI 渲成 WAV；路径从参数或环境变量取。"""
    exe = exe or os.environ.get("SCORELANG_SFIZZ")
    sfz = sfz or os.environ.get("SCORELANG_SALAMANDER")
    if not exe or not sfz:
        raise RuntimeError("需要 SCORELANG_SFIZZ 与 SCORELANG_SALAMANDER")
    subprocess.run([exe, "--sfz", sfz, "--midi", str(midi_path),
                    "--wav", str(wav_path), "--use-eot"],
                   check=True, capture_output=True, text=True)
    return {"wav": str(wav_path), "sfz": sfz, "renderer": exe}


def tokens_to_score(tokens):
    return tokenizer.to_score(tokens)


def tokens_to_md(tokens, *, time_base_us: int = 500_000,
                 bpm: float = 90.0, meter: str = "4/4") -> str:
    import s02_to_ms
    import ms_md
    score = tokenizer.to_score(tokens)
    doc, _gaps = s02_to_ms.from_s02(score, time_base_us=time_base_us)
    md = ms_md.dumps(doc)
    md = md.replace("bpm: -", f"bpm: {bpm:g}")
    md = md.replace("meter: -", f"meter: {meter}")
    return md


def write_delivery(tokens, out_dir, stem="piece", *, time_base_us: int = 500_000,
                   bpm: float = 90.0, meter: str = "4/4", render=True) -> dict:
    """写 .md；render=True 时调用现有 Song.save_delivery。"""
    import ms_md
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    md = tokens_to_md(tokens, time_base_us=time_base_us, bpm=bpm, meter=meter)
    md_path = out / f"{stem}.md"
    md_path.write_text(md, encoding="utf-8")
    result = {"md": str(md_path)}
    if render:
        from ms.task import Song
        doc = ms_md.loads(md)
        beats, beat_type = meter.split("/")
        song = Song(doc, bpm=float(bpm), meter=(int(beats), int(beat_type)))
        mid_path = out / f"{stem}.mid"
        mid_path.write_bytes(song.export_midi())
        song.export_wav(str(out / f"{stem}.wav"))
        result["mid"] = str(mid_path)
        result["wav"] = str(out / f"{stem}.wav")
        try:
            song.export_pdf(str(out / f"{stem}.pdf"))
            result["pdf"] = str(out / f"{stem}.pdf")
        except Exception as e:  # PDF 版式可单独修；不阻塞 MIDI/WAV
            result["pdf_error"] = str(e)
        if os.environ.get("SCORELANG_SFIZZ") and os.environ.get("SCORELANG_SALAMANDER"):
            result.update(render_wav_sfizz(mid_path, out / f"{stem}.wav"))
    return result
