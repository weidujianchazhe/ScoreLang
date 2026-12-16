# -*- coding: utf-8 -*-
"""S02 关系测量：只算"是什么样"，不算"好不好"。

S02 的职责是**把乐谱翻译成可核对的关系数值**，供上层（人 / LLM / 未来的语义层）读。
本模块补齐此前缺的四类关系：

  · repetition   重复与呼应——逐音比对，回答"这条主题原样说了几遍、在哪"
  · texture      声部与织体——谁在唱、几层同时动、谁在叠置、负荷怎么分
  · register     音区——分了哪几层、层间隔多大、哪些八度是空的
  · rhythm       时间——起音间隔、时值分布、切分、和声节奏
  · curves       连续参数曲线（MS curves）的形状——拐了几次、覆盖多长、是否与力度冗余
  · performance  演奏动作与踏板——踏板覆盖率、换踩间隙、奏法密度
  · relations    前后关系——呼应（问句/答句）、模进、终止候选、动机距离

三条纪律（与 `S02基础层.md` 一致）：
  1. **每个数带单位**（半音 / 小节 / 拍 / 次 / 比例），不做无单位的 0..1 归一；
  2. **每个结论给位置**（小节 / 声部 / 音符 id），让上层能指回谱面核对；
  3. **不给分、不分档**。""好了还是差了"不在这里；要比，就拿两首曲子的同名数并排放。

阈值（层间隔上限、音数门限等）一律从 `s02_weights` 的 `[relation]` 取，本文件不写死。
"""
from __future__ import annotations

import math

import s02_weights as wt

# ── 基础工具 ──────────────────────────────────────────────


def _bar_units(score) -> int:
    return max(1, score.grid_units_per_quarter * max(1, score.time_beats))


def _lines(score) -> dict:
    """按 (乐器, 声部) 分线，各线按时间排序。"""
    out = {}
    for n in sorted(score.notes, key=lambda x: (x.onset, x.id)):
        out.setdefault((int(getattr(n, "instrument_id", 1) or 1), n.voice), []).append(n)
    return out


def _median(vals):
    if not vals:
        return None
    s = sorted(vals)
    k = len(s) // 2
    return s[k] if len(s) % 2 else (s[k - 1] + s[k]) / 2.0


def _mean(vals):
    return sum(vals) / len(vals) if vals else None


def _pct(vals, q):
    if not vals:
        return None
    s = sorted(vals)
    i = min(len(s) - 1, max(0, int(round(q * (len(s) - 1)))))
    return s[i]


def _cfg(weights=None) -> dict:
    return (weights or wt.load()).get("relation", {}) or {}


# ── 1. 重复与呼应 ────────────────────────────────────────


def _bar_tokens(notes, bar: int) -> dict:
    """一条线按小节切出的逐音指纹：{小节号: ((小节内位置, 时值, 半音), ...)}。"""
    out = {}
    for n in notes:
        b = n.onset // bar + 1
        out.setdefault(b, []).append((n.onset % bar, n.duration, n.pitch.semitone))
    for b in out:
        out[b] = tuple(sorted(out[b]))
    return out


def _run_len(a: dict, b: dict, i: int, j: int, limit: int) -> int:
    """从 (i, j) 起，两处逐小节完全相同的连续长度。"""
    k = 0
    while (i + k) in a and (j + k) in a and a[i + k] == a[j + k] and k < limit:
        k += 1
    return k


def _shift_eq(a: tuple, b: tuple, delta: int) -> bool:
    """两小节是否"同型移调"：位置与时值相同，音高整体差 delta 半音。"""
    if len(a) != len(b):
        return False
    return all(x[0] == y[0] and x[1] == y[1] and y[2] - x[2] == delta
               for x, y in zip(a, b))


def repetition(score, *, min_bars: int | None = None) -> dict:
    """逐音比对：同一条线里，哪几段是**完全一样**的（含移调）。

    这是判断"主题有没有原样复读"的直接依据：`theme_statements` 就是最长那段被说了几遍。
    """
    cfg = _cfg()
    min_bars = int(min_bars if min_bars is not None else cfg.get("repeat_min_bars", 2))
    bar = _bar_units(score)
    lines = _lines(score)
    runs, transposed = [], []
    covered = set()
    longest = {"bars": 0, "statements": 0, "line": None, "at": []}

    for (inst, voice), notes in lines.items():
        toks = _bar_tokens(notes, bar)
        starts = sorted(toks)
        if len(starts) < min_bars:
            continue
        seen = set()
        for a_i, i in enumerate(starts):
            best = (0, None)
            for j in starts[a_i + 1:]:
                if j <= i:
                    continue
                if (i, j) in seen:
                    continue
                n = _run_len(toks, toks, i, j, len(starts))
                if n >= min_bars:
                    seen.add((i, j))
                    runs.append({"line": f"{inst}|{voice}", "bars": n, "at": [i, j]})
                    for k in range(n):
                        covered.add((inst, voice, i + k))
                        covered.add((inst, voice, j + k))
                    if n > best[0]:
                        best = (n, j)
            if best[0] > longest["bars"]:
                count = sum(1 for r in runs if r["line"] == f"{inst}|{voice}"
                            and r["bars"] == best[0])
                longest = {"bars": best[0], "statements": count + 1,
                           "line": f"{inst}|{voice}", "at": [i, best[1]]}

        # 移调重复：连续 ≥min_bars 小节、所有音高差同一个常数（真正的"移调再现"）
        for a_i, i in enumerate(starts):
            for j in starts[a_i + 1:]:
                if (i, j) in seen or not toks[i] or not toks[j]:
                    continue
                delta = toks[j][0][2] - toks[i][0][2]
                if delta == 0:
                    continue
                k = 0
                while ((i + k) in toks and (j + k) in toks
                       and _shift_eq(toks[i + k], toks[j + k], delta)):
                    k += 1
                if k >= min_bars:
                    transposed.append({"line": f"{inst}|{voice}", "bars": k,
                                       "at": [i, j], "semitones": delta})

    total_bars = max(1, len({(int(getattr(n, "instrument_id", 1) or 1), n.voice,
                             n.onset // bar + 1) for n in score.notes}))
    exact_bar_ratio = round(len({(a, v, b) for (a, v, b) in covered}) / total_bars, 3)
    runs.sort(key=lambda r: -r["bars"])
    return {
        "lines": len(lines),
        "verbatim_runs": runs[:12],
        "verbatim_run_count": len(runs),
        "verbatim_bar_ratio": exact_bar_ratio,
        "max_verbatim_bars": longest["bars"],
        "theme_statements": longest["statements"] if longest["bars"] else 0,
        "theme_line": longest["line"],
        "theme_at": longest["at"],
        "transposed_pairs": transposed[:12],
        "transposed_pair_count": len(transposed),
    }


# ── 2. 声部与织体 ────────────────────────────────────────


def texture(score) -> dict:
    """谁在唱、几层同时动、谁和谁叠置、负荷怎么分。"""
    bar = _bar_units(score)
    lines = _lines(score)
    by_bar_lines = {}
    for (inst, voice), notes in lines.items():
        for b in {n.onset // bar + 1 for n in notes}:
            by_bar_lines.setdefault(b, set()).add(f"{inst}|{voice}")

    voice_counts = [len(v) for _b, v in sorted(by_bar_lines.items())]
    changes = sum(1 for a, b in zip(voice_counts, voice_counts[1:]) if a != b)

    # 叠置：同刻同音高（不同线）→ 同度；差 12 的倍数 → 八度
    by_onset = {}
    for n in score.notes:
        by_onset.setdefault(n.onset, []).append(n)
    unison = octave = 0
    for _t, group in by_onset.items():
        seen = {}
        for n in group:
            key = n.pitch.semitone
            if key in seen and seen[key] != (int(getattr(n, "instrument_id", 1)),
                                             n.voice):
                unison += 1
            seen[key] = (int(getattr(n, "instrument_id", 1)), n.voice)
        for a in range(len(group)):
            for b in range(a + 1, len(group)):
                d = abs(group[a].pitch.semitone - group[b].pitch.semitone)
                if d and d % 12 == 0:
                    octave += 1

    # 负荷：谁承载最多音（主旋律声部应该是第一）
    burden = sorted(({"line": f"{i}|{v}", "notes": len(ns)}
                     for (i, v), ns in lines.items()), key=lambda x: -x["notes"])
    total = sum(x["notes"] for x in burden) or 1
    for x in burden:
        x["share"] = round(x["notes"] / total, 3)

    # 同时发声（扫描线）
    ev = []
    for n in score.notes:
        ev.append((n.onset, 1))
        ev.append((n.onset + max(1, n.duration), -1))
    ev.sort()
    cur = peak = 0
    for _t, d in ev:
        cur += d
        peak = max(peak, cur)

    return {
        "lines": len(lines),
        "voice_count_mean": round(_mean(voice_counts) or 0, 2),
        "voice_count_max": max(voice_counts) if voice_counts else 0,
        "texture_changes": changes,
        "texture_change_rate": round(changes / max(1, len(voice_counts)), 3),
        "unison_doubling": unison,
        "octave_doubling": octave,
        "polyphony_max": peak,
        "burden": burden,
        "top_line_share": burden[0]["share"] if burden else None,
        "top_line": burden[0]["line"] if burden else None,
    }


# ── 3. 音区 ──────────────────────────────────────────────


def register(score, *, sections: list | None = None, weights=None) -> dict:
    """音区分层、层间隔、空八度、各线音域。"""
    cfg = _cfg(weights)
    gap_limit = int(cfg.get("layer_gap_limit", 12))
    bar = _bar_units(score)
    semis = [n.pitch.semitone for n in score.notes]
    if not semis:
        return {"empty": True}
    uniq = sorted(set(semis))
    layers, start = [], uniq[0]
    for a, b in zip(uniq, uniq[1:]):
        if b - a > gap_limit:
            layers.append({"lo": start, "hi": a})
            start = b
    layers.append({"lo": start, "hi": uniq[-1]})
    for lay in layers:
        lay["notes"] = sum(1 for s in semis if lay["lo"] <= s <= lay["hi"])

    gaps = []
    for a, b in zip(uniq, uniq[1:]):
        if b - a > gap_limit:
            at = [n for n in score.notes if a <= n.pitch.semitone <= b]
            gaps.append({"semitones": b - a, "between": [a, b],
                         "bar": (min(x.onset for x in at) // bar + 1) if at else None})

    octs = {}
    for s in semis:
        octs[s // 12] = octs.get(s // 12, 0) + 1
    lo_o, hi_o = min(octs), max(octs)
    vacant = [o for o in range(lo_o, hi_o + 1)
              if octs.get(o, 0) <= max(2, len(semis) * 0.01)] if len(semis) > 50 else []

    peri_line = {}
    for (inst, voice), notes in _lines(score).items():
        s = [n.pitch.semitone for n in notes]
        peri_line[f"{inst}|{voice}"] = {
            "min": min(s), "max": max(s),
            "p10": _pct(s, 0.10), "p90": _pct(s, 0.90),
            "span": max(s) - min(s),
        }

    per_section = []
    for sec in (sections or []):
        inside = [n.pitch.semitone for n in score.notes
                  if (sec["start_bar"] - 1) * bar <= n.onset < sec["end_bar"] * bar]
        if inside:
            per_section.append({"id": sec.get("id"), "start_bar": sec["start_bar"],
                                "end_bar": sec["end_bar"],
                                "min": min(inside), "max": max(inside),
                                "median": _median(inside),
                                "centroid": round(_mean(inside), 2)})

    return {
        "pitch_min": min(semis), "pitch_max": max(semis),
        "centroid": round(_mean(semis), 2),
        "layers": layers,
        "layer_count": len(layers),
        "gaps": gaps,
        "gap_count": len(gaps),
        "octave_histogram": {str(k): v for k, v in sorted(octs.items())},
        "vacant_octaves": vacant,
        "per_line": peri_line,
        "per_section": per_section,
    }


# ── 4. 时间 ──────────────────────────────────────────────


def rhythm(score) -> dict:
    """起音间隔、时值分布、切分、和声节奏（用低音变化近似）。"""
    gq = max(1, score.grid_units_per_quarter)
    beats = max(1, score.time_beats)
    bar = gq * beats

    onsets = sorted({n.onset for n in score.notes})
    gaps = [(b - a) / gq for a, b in zip(onsets, onsets[1:])]
    buckets = {"<=0.25": 0, "0.25-0.5": 0, "0.5-1": 0, "1-2": 0, ">2": 0}
    for g in gaps:
        if g <= 0.25:
            buckets["<=0.25"] += 1
        elif g <= 0.5:
            buckets["0.25-0.5"] += 1
        elif g <= 1:
            buckets["0.5-1"] += 1
        elif g <= 2:
            buckets["1-2"] += 1
        else:
            buckets[">2"] += 1

    durs = [n.duration / gq for n in score.notes]
    syncopated = 0
    for n in score.notes:
        pos = n.onset % bar
        if pos % gq == 0:
            continue
        end = n.onset + max(1, n.duration)
        if (end // gq) > (n.onset // gq):
            syncopated += 1

    # 和声节奏近似：每拍取最低音，连续相同视为同一和声
    beat_low = {}
    for n in score.notes:
        k = n.onset // gq
        if k not in beat_low or n.pitch.semitone < beat_low[k]:
            beat_low[k] = n.pitch.semitone
    seq = [beat_low[k] for k in sorted(beat_low)]
    changes = sum(1 for a, b in zip(seq, seq[1:]) if a != b)
    beats_total = max(1, len(seq))

    total_span = max([n.onset + n.duration for n in score.notes] or [1])
    rest_units = sum(r.duration for r in getattr(score, "rests", []) or [])
    return {
        "onsets": len(onsets),
        "onset_gap_beats": {k: v for k, v in buckets.items()},
        "onset_gap_median": round(_median(gaps), 3) if gaps else None,
        "duration_median_beats": round(_median(durs), 3) if durs else None,
        "duration_min_beats": round(min(durs), 3) if durs else None,
        "syncopated_notes": syncopated,
        "syncopation_ratio": round(syncopated / max(1, len(score.notes)), 3),
        "changes": changes,
        "harmonic_rhythm_beats": round(beats_total / max(1, changes), 2) if changes else None,
        "rest_ratio": round(rest_units / max(1, total_span), 3),
    }


# ── 5. 连续参数曲线 ──────────────────────────────────────


def curves(score, *, samples_per_lane: int = 0) -> dict:
    """MS curves 的形状：多少条、覆盖多长、拐了几次、和音符力度是否重复表达。"""
    lanes = {}
    for c in getattr(score, "curves", []) or []:
        lanes.setdefault((int(c.instrument_id), c.param), []).append(c)
    piece_end = max([n.onset + n.duration for n in score.notes] or [1])

    out, per_param = [], {}
    for (inst, param), pts in lanes.items():
        pts.sort(key=lambda x: x.time_us)
        vals = [p.value for p in pts]
        dirs = sum(1 for a, b in zip(vals, vals[1:]) if a != b)
        turns = sum(1 for a, b, c_ in zip(vals, vals[1:], vals[2:])
                    if (b - a) * (c_ - b) < 0)
        span_us = (pts[-1].time_us - pts[0].time_us) if len(pts) > 1 else 0
        row = {"inst": inst, "param": param, "points": len(pts),
               "value_min": min(vals), "value_max": max(vals),
               "direction_changes": turns, "steps": dirs,
               "span_ratio": round(span_us / max(1, piece_end * 1000), 3)}
        per_param.setdefault(param, []).append(row)
        out.append(row)

    summary = {}
    for param, rows in per_param.items():
        summary[param] = {
            "lanes": len(rows),
            "instruments": sorted({r["inst"] for r in rows}),
            "points": sum(r["points"] for r in rows),
            "direction_changes": sum(r["direction_changes"] for r in rows),
            "span_ratio_max": max(r["span_ratio"] for r in rows),
        }

    # dynamics 曲线与音符力度是否重复表达
    redundancy = None
    dyn = [c for c in (getattr(score, "curves", []) or []) if c.param == "dynamics"]
    if dyn and score.notes:
        pairs = []
        for n in score.notes:
            if n.dynamics_permille is None:
                continue
            lane = sorted([c for c in dyn if c.instrument_id == n.instrument_id],
                          key=lambda x: x.time_us)
            if len(lane) < 2:
                continue
            t = _us_at(score, n.onset)
            v = _interp(lane, t)
            if v is not None:
                pairs.append((v, int(n.dynamics_permille)))
        if len(pairs) >= 8:
            a = [p[0] for p in pairs]
            b = [p[1] for p in pairs]
            redundancy = {"samples": len(pairs),
                          "mean_abs_diff": round(_mean([abs(x - y) for x, y in pairs]) or 0, 1),
                          "corr": round(_corr(a, b), 3)}

    return {"lanes": out, "by_param": summary, "dynamics_vs_note": redundancy}


def _us_at(score, onset_units: int) -> int:
    """S02 只有网格，没有速度；用"网格→相对时间"的单调映射做曲线采样对齐。"""
    return int(onset_units * 1_000_000 / max(1, score.grid_units_per_quarter))


def _interp(points, t: int):
    if not points:
        return None
    if t <= points[0].time_us:
        return points[0].value
    for a, b in zip(points, points[1:]):
        if a.time_us <= t <= b.time_us:
            if b.time_us == a.time_us:
                return b.value
            k = (t - a.time_us) / (b.time_us - a.time_us)
            return a.value + (b.value - a.value) * k
    return points[-1].value


def _corr(a, b):
    n = min(len(a), len(b))
    if n < 2:
        return 0.0
    ma, mb = _mean(a[:n]), _mean(b[:n])
    num = sum((a[i] - ma) * (b[i] - mb) for i in range(n))
    da = math.sqrt(sum((a[i] - ma) ** 2 for i in range(n)))
    db = math.sqrt(sum((b[i] - mb) ** 2 for i in range(n)))
    return num / (da * db) if da and db else 0.0


# ── 6. 演奏层 ────────────────────────────────────────────


def performance(score) -> dict:
    """踏板覆盖与间隙、奏法密度、力度分布。全部是执行层的客观量。"""
    gq = max(1, score.grid_units_per_quarter)
    bar = _bar_units(score)
    piece_end = max([n.onset + n.duration for n in score.notes] or [1])

    ped = getattr(score, "pedal_marks", []) or []
    by_type = {}
    for p in ped:
        by_type.setdefault(p.pedal_type, []).append(p)

    pedal_stats = {}
    for kind, marks in by_type.items():
        starts = sorted([m for m in marks if m.action_notated in ("start", "change")],
                        key=lambda x: x.onset)
        stops = sorted([m for m in marks if m.action_notated == "stop"],
                       key=lambda x: x.onset)
        covered = 0
        for s, e in zip(starts, stops):
            covered += max(0, e.onset - s.onset)
        gaps = []
        for prev_stop, nxt in zip(stops, starts[1:] if len(starts) > 1 else []):
            if nxt.onset >= prev_stop.onset:
                gaps.append((nxt.onset - prev_stop.onset) / gq)
        depths = [m.depth_permille for m in marks if m.depth_permille is not None]
        pedal_stats[kind] = {
            "marks": len(marks),
            "presses": len(starts),
            "presses_per_bar": round(len(starts) / max(1, piece_end / bar), 2),
            "coverage_ratio": round(min(1.0, covered / max(1, piece_end)), 3),
            "gap_median_beats": round(_median(gaps), 3) if gaps else None,
            "gap_min_beats": round(min(gaps), 3) if gaps else None,
            "depth_median": _median(depths) if depths else None,
        }

    acts = {}
    for a in getattr(score, "actions", []) or []:
        acts[a.kind] = acts.get(a.kind, 0) + 1
    n_notes = max(1, len(score.notes))

    vels = [n.dynamics_permille for n in score.notes if n.dynamics_permille is not None]
    return {
        "pedals": pedal_stats,
        "pedal_marks": len(ped),
        "actions": acts,
        "action_count": sum(acts.values()),
        "actions_per_note": round(sum(acts.values()) / n_notes, 4),
        "articulations": len(getattr(score, "articulations", []) or []),
        "velocity": {
            "given": len(vels),
            "min": min(vels) if vels else None,
            "max": max(vels) if vels else None,
            "mean": round(_mean(vels), 1) if vels else None,
            "std": round(_std(vels), 1) if len(vels) > 1 else 0.0,
            "distinct_levels": len(set(vels)),
        },
    }


def _std(vals):
    if len(vals) < 2:
        return 0.0
    m = _mean(vals)
    return math.sqrt(sum((v - m) ** 2 for v in vals) / len(vals))


# ── 7. 前后关系 ──────────────────────────────────────────


def relations(score, *, sections=None, phrases=None, motifs=None) -> dict:
    """呼应 / 模进 / 终止候选 / 动机距离——"前一句怎么牵住后一句"。"""
    bar = _bar_units(score)
    lines = _lines(score)
    out = {}

    # 呼应：相邻句（优先用短语，没有就用段落）尾音 → 首音的接法
    units = phrases or sections or []
    calls = []
    ends = {}
    for u in units:
        inside = [n for n in score.notes
                  if (u["start_bar"] - 1) * bar <= n.onset < u["end_bar"] * bar]
        if not inside:
            continue
        last = max(inside, key=lambda n: n.onset + n.duration)
        first = min(inside, key=lambda n: (n.onset, n.id))
        ends[u.get("id")] = (last, first)
    ordered = [u for u in units if u.get("id") in ends]
    for a, b in zip(ordered, ordered[1:]):
        (la, fa), (lb, fb) = ends[a["id"]], ends[b["id"]]
        iv = fb.pitch.semitone - la.pitch.semitone
        calls.append({
            "from": a["id"], "to": b["id"],
            "end_pitch": la.pitch.semitone, "start_pitch": fb.pitch.semitone,
            "interval": iv,
            "same_pitch": iv == 0,
            "octave": iv != 0 and iv % 12 == 0,
            "register_shift": round(_mean([n.pitch.semitone for n in
                                           [x for x in score.notes
                                            if (b["start_bar"] - 1) * bar <= x.onset
                                            < (b["end_bar"] + 1) * bar]] or [0])
                                    - _mean([n.pitch.semitone for n in
                                             [x for x in score.notes
                                              if (a["start_bar"] - 1) * bar <= x.onset
                                              < (a["end_bar"] + 1) * bar]] or [0]), 1),
        })
    out["call_response"] = calls

    # 模进：同一线里，连续两段（2 小节）呈固定音程平移
    seqs = []
    for (inst, voice), notes in lines.items():
        toks = _bar_tokens(notes, bar)
        starts = sorted(toks)
        for i in starts:
            for j in starts:
                if j <= i:
                    continue
                a, b = toks[i], toks[j]
                if len(a) != len(b) or not a:
                    continue
                diffs = [y[2] - x[2] for x, y in zip(a, b)]
                if len(set(diffs)) == 1 and diffs[0] != 0:
                    seqs.append({"line": f"{inst}|{voice}", "from_bar": i,
                                 "to_bar": j, "semitones": diffs[0],
                                 "notes": len(a)})
    seqs.sort(key=lambda x: (-x["notes"], x["from_bar"]))
    out["sequences"] = seqs[:12]
    out["sequence_count"] = len(seqs)

    # 终止候选：段末音是长音（≥1 小节）且低音在它之前有 4/5 度下行
    cads = []
    for u in (sections or []):
        inside = [n for n in score.notes
                  if (u["start_bar"] - 1) * bar <= n.onset < u["end_bar"] * bar]
        if not inside:
            continue
        last = max(inside, key=lambda n: n.onset + n.duration)
        if last.duration < bar:
            continue
        bass = [n for n in inside if n.pitch.semitone <= min(x.pitch.semitone for x in inside) + 5]
        if len(bass) >= 2:
            a, b = bass[-2], bass[-1]
            iv = b.pitch.semitone - a.pitch.semitone
            if iv in (-5, 5, -7, 7, -12):
                cads.append({"section": u.get("id"), "bar": b.onset // bar + 1,
                             "bass_interval": iv,
                             "melody_pitch": last.pitch.semitone,
                             "length_bars": round(last.duration / bar, 2)})
    out["cadence_candidates"] = cads

    # 动机距离：同一动机两次出现隔多少小节（越远越像"回忆"）
    dist = []
    for m in (motifs or []):
        occ = m.get("occurrences") or []
        if len(occ) < 2:
            continue
        bars = sorted({int(o.get("bar") or 0) for o in occ})
        for a, b in zip(bars, bars[1:]):
            dist.append(b - a)
    out["motif_distances"] = {
        "pairs": len(dist),
        "median_bars": _median(dist),
        "max_bars": max(dist) if dist else None,
    }
    return out


# ── 汇总 ────────────────────────────────────────────────


def analyze(score, *, sections=None, phrases=None, motifs=None, weights=None) -> dict:
    """把上面七类关系一次算完。不产生任何 0..1 分数。"""
    return {
        "repetition": repetition(score),
        "texture": texture(score),
        "register": register(score, sections=sections, weights=weights),
        "rhythm": rhythm(score),
        "curves": curves(score),
        "performance": performance(score),
        "relations": relations(score, sections=sections, phrases=phrases, motifs=motifs),
    }
