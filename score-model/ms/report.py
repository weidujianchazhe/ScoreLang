# -*- coding: utf-8 -*-
"""分析报告：给一首曲子做结构与演奏分析。

输出的 `measures` 是**测量表**（数值 + 位置），不是分数：
想判断"好不好"请去听，或用 `s02_taste`（人类偏好层）。
"""
from __future__ import annotations


def report(spec_or_song, *, intent: dict | None = None,
           include_diagnosis: bool = True) -> dict:
    """`ms.report(spec)` / `ms.report(song)` → {summary, measures, capability, sections, diagnosis?}。"""
    from .task import Song, build

    song = build(spec_or_song) if isinstance(spec_or_song, dict) else spec_or_song
    if not isinstance(song, Song):
        raise TypeError("需要 spec dict 或 Song")
    from ms_to_s02 import to_s02
    from s02_api import build_payload
    from s02_capability import analyze as _capability
    from s02_measures import describe as _measure

    tb = int(round(60_000_000 / song.bpm))
    score, _rep = to_s02(song._doc, time_base_us=tb)
    payload = build_payload(score)
    measures = _measure(score, sections=payload.get("sections"),
                        phrases=payload.get("phrases"))
    out = {"summary": song.summary(),
           "measures": measures,
           "capability": _capability(song._doc),
           "sections": payload.get("sections", [])}
    if intent:
        try:
            from s02_intent import compare as _intent
            out["intent_check"] = _intent(intent, measures)
        except Exception as exc:  # noqa: BLE001
            out["intent_check"] = {"error": str(exc)}
    if include_diagnosis:
        spec = getattr(song, "_spec", None)
        if isinstance(spec, dict):
            try:
                from .diagnose import findings_for, summary_text
                fs = findings_for(spec, out, intent)
                out["diagnosis"] = {"findings": fs, "summary": summary_text(fs)}
            except Exception as exc:  # noqa: BLE001
                out["diagnosis"] = {"error": str(exc)}
    return out


def _facts_text(measures: dict) -> str:
    f = (measures or {}).get("facts") or {}
    if not f:
        return ""
    piece, dens = f.get("piece") or {}, f.get("density") or {}
    rep, tex = f.get("repetition") or {}, f.get("texture") or {}
    reg, rhy = f.get("register") or {}, f.get("rhythm") or {}
    bits = [f"{piece.get('notes')} 音 / {piece.get('bars')} 小节",
            f"密度均值 {dens.get('mean')}（CV {dens.get('cv')}）",
            f"逐音重复 {rep.get('verbatim_bar_ratio', 0):.0%}"
            f"（最长主题 {rep.get('max_verbatim_bars')} 小节 ×{rep.get('theme_statements')}）",
            f"织体均值 {tex.get('voice_count_mean')} 层",
            f"音区 {reg.get('pitch_min')}–{reg.get('pitch_max')}（{reg.get('layer_count')} 层）",
            f"起音间隔中位 {rhy.get('onset_gap_median')} 拍"]
    return "测量：" + " · ".join(bits)


def text(rep: dict) -> str:
    """把 report dict 变成人类的简短文本（含诊断位置）。"""
    lines = []
    s = rep.get("summary") or {}
    lines.append("摘要：" + " · ".join(f"{k}={v}" for k, v in s.items()))
    ft = _facts_text(rep.get("measures") or {})
    if ft:
        lines.append(ft)
    v = (rep.get("measures") or {}).get("violation_counts") or {}
    if v:
        lines.append("约束违反：" + "、".join(f"{k}×{n}" for k, n in v.items()))
    diag = rep.get("diagnosis") or {}
    fs = diag.get("findings") or []
    if fs:
        lines.append(f"诊断：{len(fs)} 条")
        for f in fs:
            w = f.get("where") or {}
            loc = " ".join(f"{k}={v2}" for k, v2 in w.items())
            lines.append(f"  [{f['severity']}] {f['code']} @ {loc}：{f['why']}；"
                         f"建议 {f['suggestion']}；复核：{f['verify']}")
    elif diag:
        lines.append("诊断：未发现可定位的问题")
    return "\n".join(lines)


__all__ = ["report"]
