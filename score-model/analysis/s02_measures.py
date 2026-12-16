# -*- coding: utf-8 -*-
"""S02 结构测量表：把一首曲子翻译成**可核对的关系数值**。

这里曾经是 `s02_quality.py`（13 项 0..1 指标 + 高/中/低档 + 覆盖度）。
那套东西的问题不是算错，而是**用错了**：一旦有 0..1 的分和"高/中/低"，
就会被当成"这首曲子好不好"的判据，AI 写曲子就会去追分，而不是去听。

现在只输出三类东西：

  1. `facts`      原始量，带单位（半音/小节/拍/次/比例），分域组织；
  2. `violations` 硬约束被违反的事实（音区断层、跨度超限、同键重叠、踏板串联）——
                  这些是"谱面自相矛盾"，不是"艺术水平低"，binary 判断，可指到小节；
  3. `coverage`   这次能算多少（数据不足就明确说不足，不猜）。

**没有分数、没有档位、没有加权总分。** 要比两首曲子，拿同名数值并排看；
要判断好听，去听，或者用 `s02_taste`（人类偏好层），两者都不在这里。
"""
from __future__ import annotations

import s02_relation as rel
import s02_weights as wt

# 每个域的"这个数在说什么"，报告里直接展示，避免读者自己猜
EXPLAIN = {
    "piece": "规模：音符数 / 小节数 / 时长（拍）/ 乐器数",
    "density": "密度：每小节音数，以及它的极差与变异系数（疏密变化的幅度）",
    "sections": "分段：段长序列、段长 CV、段间特征距离（切分由段内方差下降得出）",
    "motif": "动机：签名的重复长度、出现次数、变体数",
    "repetition": "重复：逐音完全相同的小节比例、最长主题说了几遍、移调重复对数",
    "texture": "织体：同时几层、声部配置换了几次、叠置数、谁承载最多音",
    "register": "音区：分了几层、层间隔、空八度、各线音域",
    "rhythm": "时间：起音间隔分布、时值中位、切分比例、和声节奏（拍/和声）",
    "curves": "曲线：MS 连续参数的点数、拐点、覆盖比例、与音符力度是否重复表达",
    "performance": "演奏：踏板覆盖率与换踩间隙、奏法密度、力度分布",
    "relations": "前后关系：句间呼应接法、模进对数、终止候选、动机回访距离",
    "ending": "收束：各乐器最后结束时间错落（占曲长比例）、末音力度相对、延音比例",
}


VIOLATION_EXPLAIN = {
    "register_gap": "相邻音区层之间空出 > 12 半音，中间没有音符承载",
    "hand_stretch": "同一声部同时按下 12~16 半音（八度以上、十度以内），需要大手或滚奏",
    "duplicate_note": "同一个音（同起音同时值同声部）被写了两遍：一次击键只能发一个音",
    "same_pitch_overlap": "同乐器同音高，前音还没放就按下一次（时值实质重叠）",
    "pedal_chain": "抬脚到再踩几乎无缝，会被判定为同一踏板，音一路延到尾",
}


def _mean(v):
    return sum(v) / len(v) if v else None


def _std(v):
    if len(v) < 2:
        return 0.0
    m = _mean(v)
    return (sum((x - m) ** 2 for x in v) / len(v)) ** 0.5


def _bar(score) -> int:
    return max(1, score.grid_units_per_quarter * max(1, score.time_beats))


KEYED_HINTS = ("piano", "harp", "celesta", "vibraphone", "marimba", "organ",
               "harpsichord", "glockenspiel", "keyboard")


def _keyed_instruments(score) -> set:
    """哪些乐器实例是"用手的键盘/槌击类"——只有它们才谈单手跨度。"""
    out = set()
    for ins in getattr(score, "instruments", []) or []:
        typ = str((ins.get("type") if isinstance(ins, dict) else getattr(ins, "type", "")) or "")
        iid = (ins.get("id") if isinstance(ins, dict) else getattr(ins, "id", "1"))
        try:
            num = int(str(iid).lstrip("Pp"))
        except (TypeError, ValueError):
            num = 1
        if any(h in typ.lower() for h in KEYED_HINTS):
            out.add(num)
    return out


def _density(score) -> dict:
    bar = _bar(score)
    counts = {}
    for n in score.notes:
        counts.setdefault(n.onset // bar + 1, 0)
        counts[n.onset // bar + 1] += 1
    total_bars = max(counts) if counts else 0
    series = [counts.get(i, 0) for i in range(1, total_bars + 1)]
    mean = _mean(series)
    return {
        "per_bar": series,
        "mean": round(mean, 2) if mean is not None else None,
        "max": max(series) if series else 0,
        "min": min(series) if series else 0,
        "range": (max(series) - min(series)) if series else 0,
        "cv": round(_std(series) / mean, 3) if mean else None,
        "bars": total_bars,
    }


def _violations(score, *, weights=None) -> list:
    """硬约束违反＝谱面自相矛盾的地方（不是"分低"）。"""
    cfg = (weights or wt.load())
    hcfg = cfg.get("fingering", {}) or {}
    rcfg = cfg.get("relation", {}) or {}
    bar = _bar(score)
    gq = max(1, score.grid_units_per_quarter)
    hard_span = float(hcfg.get("hard_limit", 16))
    gap_limit = int(rcfg.get("layer_gap_limit", 12))
    out = []

    # 1 音区断层：相邻音区层之间 > 12 半音
    semis = sorted({n.pitch.semitone for n in score.notes})
    for a, b in zip(semis, semis[1:]):
        if b - a > gap_limit:
            near = [n for n in score.notes if a <= n.pitch.semitone <= b]
            out.append({
                "code": "register_gap",
                "where": {"bar": (min(n.onset for n in near) // bar + 1) if near else None,
                          "between": [a, b]},
                "why": f"音区层之间空出 {b - a} 半音（> {gap_limit}）：中间没有音符承载",
                "detail": "听感会变成「地下一坨 + 天上一根」；要么填内声部，要么把两层靠近",
            })

    # 2 单手伸张：12 半音（八度）到 16 半音（十度）之间——键盘乐器要"大手"才够
    #   注意：>16 的簇会被 `_split_clusters` 当成两只手拆开，所以这里只报"伸张"，
    #   不报"够不到"（够不到是拆不开的那种，工具无法从谱面判定是手还是两个声部）
    from s02_fingering import _split_clusters  # 同一套分簇口径，不另造一套
    span_ok = float(hcfg.get("span_limit", 12))
    keyed = _keyed_instruments(score)
    by_onset = {}
    for n in score.notes:
        if int(getattr(n, "instrument_id", 1) or 1) not in keyed:
            continue
        by_onset.setdefault((n.onset, int(getattr(n, "instrument_id", 1) or 1),
                             n.voice), []).append(n)
    for (onset, _inst, voice), group in by_onset.items():
        for cluster in _split_clusters([x.pitch.semitone for x in group],
                                       hard_limit=int(hard_span),
                                       two_hand_gap=int(hard_span) + 1):
            s = sorted(cluster)
            if len(s) >= 2 and span_ok < (s[-1] - s[0]) <= hard_span:
                out.append({
                    "code": "hand_stretch",
                    "where": {"bar": onset // bar + 1, "voice": voice,
                              "span": s[-1] - s[0]},
                    "why": f"同一声部同时按下 {s[-1] - s[0]} 半音"
                           f"（超过八度 {span_ok:.0f}，未到十度 {hard_span:.0f}）",
                    "detail": "需要大手或滚奏；若演奏者手小，把这组音错开或拆声部",
                })

    # 3 同键冲突：分两种，别混成一个数
    #   3a duplicate_note —— 同一键在同一时刻被写了两遍（同起音、同时值、同声部）：
    #      钢琴只有一次击键，播放时会叠力度或被吃掉，属于谱面自身重复。
    #   3b same_pitch_overlap —— 前音还没放就按下一次（时值实质重叠）：
    #      会产生二次击键/咔哒。MIDI 转谱常见的 sustain 假重叠先滤掉。
    last = {}
    for n in sorted(score.notes, key=lambda x: (x.onset, x.id)):
        key = (int(getattr(n, "instrument_id", 1) or 1), n.pitch.semitone)
        prev = last.get(key)
        if prev is not None:
            if (prev.onset == n.onset and prev.duration == n.duration
                    and prev.voice == n.voice):
                out.append({
                    "code": "duplicate_note",
                    "where": {"bar": n.onset // bar + 1, "pitch": n.pitch.semitone,
                              "voice": n.voice, "prev": prev.id, "now": n.id},
                    "why": f"{prev.id} 与 {n.id} 是同一个音（同起音同时值同声部）写了两遍",
                    "detail": "一次击键只能发一个音；重复写会让力度叠加或前音被吃掉",
                })
            else:
                overlap = prev.onset + prev.duration - n.onset
                sustain = str(getattr(prev, "release_state", "given")) == "sustaining"
                material = overlap >= max(1, min(prev.duration, n.duration) * 0.5)
                if overlap > 0 and not sustain and material:
                    out.append({
                        "code": "same_pitch_overlap",
                        "where": {"bar": n.onset // bar + 1, "pitch": n.pitch.semitone,
                                  "prev": prev.id, "now": n.id,
                                  "overlap_units": overlap},
                        "why": f"同乐器同音高 {prev.id} 与 {n.id} 时值实质重叠（{overlap} grid）",
                        "detail": "会产生二次击键/咔哒，或把前音吃掉",
                    })
        last[key] = n

    # 4 踏板串联：抬脚到下一次踩下几乎无缝 → 会被链成一个长踏板
    marks = sorted(getattr(score, "pedal_marks", []) or [], key=lambda x: x.onset)
    stops = [m for m in marks if m.action_notated == "stop"]
    starts = [m for m in marks if m.action_notated in ("start", "change")]
    tol = gq * float(rcfg.get("pedal_gap_min_beats", 0.1))
    for st, nx in zip(stops, starts[1:] if len(starts) > 1 else []):
        if 0 <= nx.onset - st.onset < tol:
            out.append({
                "code": "pedal_chain",
                "where": {"bar": nx.onset // bar + 1,
                          "gap_beats": round((nx.onset - st.onset) / gq, 3)},
                "why": f"踏板抬脚到再踩只隔 {(nx.onset - st.onset) / gq:.2f} 拍",
                "detail": "短于容差会被判定为同一踏板，音会一路延到尾（整曲糊）",
            })
    return out


def _ending(score) -> dict:
    """各乐器怎么结束：错落（占曲长）、末音力度相对、是否自然延音。纯事实。"""
    bar = _bar(score)
    by = {}
    for n in score.notes:
        iid = int(getattr(n, "instrument_id", 1) or 1)
        end = n.onset + n.duration
        d = by.get(iid)
        if d is None or end >= d["last_end"]:
            by[iid] = {"inst": iid, "last_end": end,
                       "last_permille": n.dynamics_permille,
                       "release_state": getattr(n, "release_state", "given")}
    if not by:
        return {}
    ends = [d["last_end"] for d in by.values()]
    piece_end = max(ends) or 1
    perms = [d["last_permille"] for d in by.values() if d["last_permille"] is not None]
    allp = _mean([n.dynamics_permille for n in score.notes
                  if n.dynamics_permille is not None])
    return {
        "instruments": len(by),
        "stagger_units": max(ends) - min(ends),
        "stagger_ratio": round((max(ends) - min(ends)) / piece_end, 3),
        "last_bar": {str(d["inst"]): d["last_end"] // bar + 1 for d in by.values()},
        "last_permille": {str(d["inst"]): d["last_permille"] for d in by.values()},
        "mean_permille": round(allp, 1) if allp else None,
        "last_vs_mean": round((_mean(perms) or 0) - (allp or 0), 1) if perms and allp else None,
        "sustain_ratio": round(sum(1 for d in by.values()
                                   if d["release_state"] == "sustaining") / len(by), 3),
    }


def describe(score, *, sections=None, phrases=None, motifs=None,
             provisional_tags=None, weights=None) -> dict:
    """一首曲子的结构测量表（无分数）。"""
    cfg = weights if isinstance(weights, dict) else wt.load(weights)
    rels = rel.analyze(score, sections=sections, phrases=phrases,
                       motifs=motifs, weights=cfg)
    bar = _bar(score)
    bars = max(1, (max([n.onset + n.duration for n in score.notes] or [1]) + bar - 1) // bar)
    notes = len(score.notes)
    dens = _density(score)

    sec_facts = {}
    if sections:
        lens = [max(1, int(s["end_bar"]) - int(s["start_bar"]) + 1) for s in sections]
        mean = _mean(lens)
        cents = []
        for s in sections:
            ps = rel.register(score, sections=[s], weights=cfg)["per_section"]
            cents.append(ps[0]["centroid"] if ps else None)
        dists = [abs((a or 0) - (b or 0)) for a, b in zip(cents, cents[1:])]
        # 张力轨迹（逐段纵向张力均值）——用来描述"峰在哪、回落多少"，不是分数
        trace = []
        try:
            import s02_harmony as hm
            hz = {w["window"]: w.get("v_tension_mean") or 0.0
                  for w in hm.analyze(score)["windows"]}
            for s in sections:
                vals = [hz.get(b, 0.0) for b in
                        range(int(s["start_bar"]), int(s["end_bar"]) + 1)]
                trace.append(round(_mean(vals) or 0.0, 3))
        except Exception:
            trace = []
        peak_at = round(trace.index(max(trace)) / max(1, len(trace) - 1), 3) if trace else None
        rng = (max(trace) - min(trace)) if trace else 0
        sec_facts = {
            "count": len(sections),
            "lengths": lens,
            "length_mean": round(mean, 2) if mean else None,
            "length_cv": round(_std(lens) / mean, 3) if mean else None,
            "adjacent_centroid_shift": [round(x, 1) for x in dists],
            "first_last_centroid_distance": round(abs((cents[0] or 0) - (cents[-1] or 0)), 1)
            if cents and cents[0] is not None and cents[-1] is not None else None,
            "tension_trace": trace,
            "tension_peak_at": peak_at,
            "tension_rise": round((max(trace) - trace[0]) / rng, 3) if trace and rng else None,
            "tension_fall": round((max(trace) - trace[-1]) / rng, 3) if trace and rng else None,
            "provisional_tags": provisional_tags or [],
        }

    motif_facts = {}
    if motifs:
        covered = sum(int(m.get("length") or 0) * int(m.get("count") or 0) for m in motifs)
        motif_facts = {
            "count": len(motifs),
            "covered_notes": covered,
            "coverage": round(covered / max(1, notes), 3),
            "longest": max((int(m.get("length") or 0) for m in motifs), default=0),
        }

    facts = {
        "piece": {"notes": notes, "bars": bars,
                  "beats": bars * max(1, score.time_beats),
                  "instruments": len(getattr(score, "instruments", []) or []),
                  "key_fifths": getattr(score, "key_fifths", 0),
                  "meter": [score.time_beats, getattr(score, "time_beat_type", 4)]},
        "density": dens,
        "sections": sec_facts,
        "motif": motif_facts,
        "repetition": rels["repetition"],
        "texture": rels["texture"],
        "register": rels["register"],
        "rhythm": rels["rhythm"],
        "curves": rels["curves"],
        "performance": rels["performance"],
        "relations": rels["relations"],
        "ending": _ending(score),
    }

    missing = [k for k, v in facts.items() if not v]
    raw = _violations(score, weights=cfg)
    # 同一类违反可能上百条（踏板串联典型）；计数给全，明细截断，避免淹没报告
    groups = {}
    for v in raw:
        groups.setdefault(v["code"], []).append(v)
    violations, counts = [], {}
    for code, items in groups.items():
        counts[code] = len(items)
        violations.extend(items[:20])

    return {
        "facts": facts,
        "violations": violations,
        "violation_counts": counts,
        "violation_codes": sorted(counts),
        "coverage": round((len(facts) - len(missing)) / len(facts), 2),
        "missing": missing,
        "explain": EXPLAIN,
        "violation_explain": VIOLATION_EXPLAIN,
        "note": ("这是**测量表**：数值描述关系（多密、多像、隔多远、够不够得着），"
                 "不描述好坏，也不给分。比较两首曲子请并排放同名数值；"
                 "「好听」不在这里判断（见 `s02_taste`，那是人类偏好层）。"),
    }


def to_text(m: dict) -> str:
    """给人看的紧凑版（CLI 用）。"""
    f = m["facts"]
    lines = []
    p = f["piece"]
    lines.append(f"规模    {p['notes']} 音 / {p['bars']} 小节 / {p['instruments']} 件乐器")
    d = f["density"]
    lines.append(f"密度    每小节均值 {d['mean']}（极差 {d['range']}，CV {d['cv']}）")
    r = f["repetition"]
    lines.append(f"重复    逐音相同小节 {r['verbatim_bar_ratio']:.0%}"
                 f" · 最长主题 {r['max_verbatim_bars']} 小节 × {r['theme_statements']} 遍"
                 f" · 移调对 {r['transposed_pair_count']}")
    t = f["texture"]
    lines.append(f"织体    平均 {t['voice_count_mean']} 层 / 峰值 {t['polyphony_max']} 声"
                 f" · 配置变化 {t['texture_changes']} 次"
                 f" · 主声部占 {t['top_line_share']:.0%}（{t['top_line']}）")
    g = f["register"]
    lines.append(f"音区    {g['pitch_min']}–{g['pitch_max']}（重心 {g['centroid']}）"
                 f" · {g['layer_count']} 层 · 断层 {g['gap_count']} 处"
                 f" · 空八度 {g['vacant_octaves']}")
    rh = f["rhythm"]
    lines.append(f"时间    起音间隔中位 {rh['onset_gap_median']} 拍"
                 f" · 切分 {rh['syncopation_ratio']:.0%}"
                 f" · 和声节奏 {rh['harmonic_rhythm_beats']} 拍/次")
    pf = f["performance"]
    ped = pf["pedals"].get("sustain") or {}
    if ped:
        lines.append(f"踏板    覆盖 {ped['coverage_ratio']:.0%}"
                     f" · 每小节 {ped['presses_per_bar']} 次"
                     f" · 最小间隙 {ped['gap_min_beats']} 拍")
    ca = f["relations"]["call_response"]
    if ca:
        joins = "、".join(f"{c['from']}→{c['to']}({c['interval']:+d})" for c in ca[:6])
        lines.append(f"呼应    {joins}")
    lines.append(f"约束    违反 {sum(m['violation_counts'].values())} 处"
                 + (f"：{'/'.join(m['violation_codes'])}" if m["violation_codes"] else ""))
    if m["missing"]:
        lines.append(f"未算    {'、'.join(m['missing'])}（数据不足）")
    return "\n".join(lines)
