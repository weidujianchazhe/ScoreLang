# -*- coding: utf-8 -*-
"""S03-a 主题档案：谁被记住、每次出现长什么样、隔多远。

这一层不判好坏，只回答三个可核对的问题：

1. 一首曲子里有哪几块"会被记住"的材料（主题 A/B/C）；
2. 每一块每次出现的位置、移调、音区、厚度、力度；
3. 它消失了多久（回归距离）——这个数直接指向"没有记忆点"。

口径与 S02 一致：分线用 `s02_relation._lines`，小节单位用 `s02_relation._bar_units`，
不另造一套。所有匹配都归一到**音程形**，所以移调再现能被认出来。
"""
from __future__ import annotations

import s02_relation as rel

# 一个"主题"至少要几小节、几个音，否则单个和弦也会被当成主题
MIN_BARS = 3
MIN_NOTES = 6


def _shape(tokens: tuple) -> tuple:
    """把一小节的逐音数据归一成"音程形"：位置、时值不变，音高换成相对第一个音的音程。

    这样 A 段与它升高八度的再现会得到同一个 shape —— 移调再现才算"同一个主题"。
    """
    if not tokens:
        return ()
    base = tokens[0][2]
    return tuple((o, d, p - base) for (o, d, p) in tokens)


def _contour(tokens: tuple) -> tuple:
    """轮廓形：只留"时值 + 上行/下行/持平"，不看具体音程。

    真旋律很少逐音重复（会改一个音、改一处节奏），严格形找不到时用这个兜底，
    结果会标 `match=contour`，读解里也写"按轮廓近似"。
    """
    if len(tokens) < 2:
        return ()
    ps = [x[2] for x in tokens]
    return tuple((tokens[i][1], 0 if ps[i + 1] == ps[i] else (1 if ps[i + 1] > ps[i] else -1))
                 for i in range(len(ps) - 1))


def _tok(notes, bar: int) -> dict:
    """一条线按小节切出的逐音指纹：{小节号: ((小节内位置, 时值, 半音), ...)}。"""
    out = {}
    for n in notes:
        b = n.onset // bar + 1
        out.setdefault(b, []).append((n.onset % bar, n.duration, n.pitch.semitone))
    for b in out:
        out[b] = tuple(sorted(out[b]))
    return out


def _sig_text(shape_seq: tuple, gq: int = 480) -> str:
    """人能读的签名：前几个音程 / 上下行 + 节奏型（时值换算成拍）。"""
    ivs, signs, rh = [], [], []
    for s in shape_seq:
        for x in s:
            if len(x) == 3:
                ivs.append(x[2])
                rh.append(x[1])
            else:
                signs.append(x[1])
                rh.append(x[0])
    if ivs:
        steps = [b - a for a, b in zip(ivs, ivs[1:])][:4]
        head = "iv=" + (",".join(f"{d:+d}" for d in steps) if steps else "—")
    else:
        head = "走向=" + ("".join("↑" if x > 0 else ("↓" if x < 0 else "=") for x in signs[:5])
                          or "—")
    beat = " ".join(f"{round(v / max(1, gq), 2):g}" for v in rh[:4])
    return f"{head} 拍={beat}"


def _blocks(sig: dict, index: dict, min_bars: int, min_notes: int = MIN_NOTES) -> list:
    """所有"同型重复"块：同一 shape 序列在两处连续出现（含移调）。"""
    out = []
    for i in sorted(sig):
        for j in index.get(sig[i], ()):
            if j <= i:
                continue
            if i - 1 in sig and j - 1 in sig and sig[i - 1] == sig[j - 1]:
                continue                      # 不是极大块，从更靠前的地方已经记过
            k = 0
            while (i + k) in sig and (j + k) in sig and sig[i + k] == sig[j + k]:
                k += 1
            notes = sum(len(sig[i + t]) for t in range(k))
            if k >= min_bars and notes >= min_notes:
                out.append({"line": None, "start": i, "other": j,
                            "bars": k, "notes": notes})
    return out


def _kept_overlap(occ: list, s: int, bars: int) -> bool:
    """新起点是否与已收的某次陈述重叠——重叠的不算"再一次"，否则 A B A B 型主题会数成 3 遍。"""
    return any(s < o + bars and o < s + bars for o in occ)


def _statement(notes_by_bar: dict, start: int, bars: int, ref_first: int) -> dict:
    """一次主题陈述的可核对元数据。"""
    ns = [n for b in range(start, start + bars) for n in notes_by_bar.get(b, [])]
    if not ns:
        return {}
    onsets = sorted({n.onset for n in ns})
    per_onset = [sum(1 for n in ns if n.onset == t) for t in onsets]
    return {
        "bar": start,
        "bars": bars,
        "transpose": ns[0].pitch.semitone - ref_first,
        "register": round(sum(n.pitch.semitone for n in ns) / len(ns), 1),
        "thickness": round(sum(per_onset) / len(per_onset), 2),
        "permille": round(sum(n.dynamics_permille or 0 for n in ns) / len(ns), 0),
        "notes": len(ns),
    }


def _opening(score, *, bars: int = 4) -> dict:
    """开头立住的材料有没有再回来——"引了不回来"是最常见的没有记忆点。"""
    bar = rel._bar_units(score)
    lines = rel._lines(score)
    if not lines:
        return {}
    # 开头用哪条线：前 2*bars 小节里音最多的那条（通常就是主旋律）
    def head_notes(ns):
        return sum(1 for n in ns if n.onset < bars * 2 * bar)
    key = max(lines, key=lambda k: head_notes(lines[k]))
    inst, voice = key
    toks = _tok(lines[key], bar)
    sig = {b: _shape(t) for b, t in toks.items() if len(t) >= 2}
    if not all(b in sig for b in range(1, bars + 1)):
        return {}
    seq = tuple(sig[b] for b in range(1, bars + 1))
    later = [b for b in sorted(sig) if b > bars
             and all((b + t) in sig for t in range(bars))
             and tuple(sig[b + t] for t in range(bars)) == seq]
    return {
        "bars": bars,
        "line": f"{inst}|{voice}",
        "span": [1, bars],
        "returned": bool(later),
        "at": later[0] if later else None,
        "distance_bars": (later[0] - bars - 1) if later else None,
        "occurrences": later,
    }


def profile(score, *, min_bars: int = MIN_BARS, max_themes: int = 3,
            mode: str = "exact", _fallback: bool = True) -> dict:
    """主题档案。返回 {"themes": [...], "main": "A", "note": "..."}。

    mode="exact" 逐音比对；找不到时退到 "contour"（只比上下行轮廓），结果标 `match=contour`。
    """
    min_bars = int(min_bars or MIN_BARS)
    shaper = _shape if mode == "exact" else _contour
    bar = rel._bar_units(score)
    lines = rel._lines(score)
    if not score.notes:
        return {"themes": [], "main": None, "note": "空谱"}

    total_bars = max(1, (max(n.onset + n.duration for n in score.notes) + bar - 1) // bar)

    themes = []
    for (inst, voice), notes in lines.items():
        toks = _tok(notes, bar)
        if len(toks) < min_bars:
            continue
        sig = {b: shaper(t) for b, t in toks.items()}
        sig = {b: s for b, s in sig.items() if len(s) >= 2}   # 单音小节太泛，不参与
        index = {}
        for b, s in sig.items():
            index.setdefault(s, []).append(b)
        blocks = _blocks(sig, index, min_bars,
                         MIN_NOTES if mode == 'exact' else max(MIN_NOTES, 8))
        if not blocks:
            continue

        notes_by_bar = {}
        for n in notes:
            notes_by_bar.setdefault(n.onset // bar + 1, []).append(n)

        covered = set()
        blocks.sort(key=lambda x: (-x["bars"], -x["notes"]))
        for blk in blocks:
            seq = tuple(sig[blk["start"] + t] for t in range(blk["bars"]))
            occ = []
            for s in sorted(sig):
                if _kept_overlap(occ, s, blk["bars"]):
                    continue                  # 与已收的某次陈述重叠，不算另一次
                if all((s + t) in sig for t in range(blk["bars"])) and \
                        tuple(sig[s + t] for t in range(blk["bars"])) == seq:
                    occ.append(s)
            if len(occ) < 2:
                continue
            # 任何一次出现压在已归属的主题上，就不要了（避免 A 的片段又变成 B）
            if any(b in covered for s in occ
                   for b in range(s, s + blk["bars"])):
                continue
            ref_first = notes_by_bar[occ[0]][0].pitch.semitone
            stmts = [_statement(notes_by_bar, s, blk["bars"], ref_first) for s in occ]
            stmts = [x for x in stmts if x]
            if len(stmts) < 2:
                continue

            gaps = [b["bar"] - (a["bar"] + a["bars"]) for a, b in zip(stmts, stmts[1:])]
            gap_spans = [{"from_bar": a["bar"] + a["bars"],
                          "to_bar": b["bar"] - 1,
                          "bars": b["bar"] - a["bar"] - a["bars"]}
                         for a, b in zip(stmts, stmts[1:])]
            max_gap = max(gaps) if gaps else 0
            verbatim = (len({s["transpose"] for s in stmts}) == 1
                        and len({s["thickness"] for s in stmts}) <= 2)
            themes.append({
                "line": f"{inst}|{voice}",
                "signature": _sig_text(seq, score.grid_units_per_quarter),
                "match": mode,
                "length_bars": blk["bars"],
                "count": len(stmts),
                "total_bars": blk["bars"] * len(stmts),
                "share_of_piece": round(blk["bars"] * len(stmts) / total_bars, 3),
                "first_bar": stmts[0]["bar"],
                "last_bar": stmts[-1]["bar"],
                "max_gap_bars": max_gap,
                "max_gap_ratio": round(max_gap / total_bars, 3),
                "gaps": gap_spans,
                "transposed": any(s["transpose"] for s in stmts),
                "verbatim": verbatim,
                "statements": stmts,
                "_seq": seq,
            })
            for s in occ:
                for t in range(blk["bars"]):
                    covered.add(s + t)
            if len(themes) >= max_themes:
                break
        if len(themes) >= max_themes:
            break

    themes.sort(key=lambda t: (-t["total_bars"], t["first_bar"]))
    if not themes and _fallback:
        # 逐音比对找不到，依次退：2 小节 → 上下行轮廓 3 小节 → 轮廓 2 小节
        for m, mb in (("exact", 2), ("contour", 4), ("contour", 3)):
            if (m, mb) == (mode, min_bars):
                continue
            out = profile(score, min_bars=mb, max_themes=max_themes, mode=m,
                          _fallback=False)
            if out.get("themes"):
                how = "2 小节" if m == "exact" else f"上下行轮廓（{mb} 小节）"
                out["note"] = f"逐音比对没有找到重复，改用{how}近似。" + str(out.get("note") or "")
                return out
    for i, t in enumerate(themes):
        t["id"] = chr(ord("A") + i)
        t.pop("_seq", None)
        if t["count"] == 1:
            t["status"] = "introduced_only"
        elif t["verbatim"] and t["count"] >= 3:
            t["status"] = "repeated_verbatim"
        elif t["max_gap_ratio"] >= 0.35:
            t["status"] = "returned_late"
        else:
            t["status"] = "returned"

    return {
        "themes": themes,
        "main": themes[0]["id"] if themes else None,
        "opening": _opening(score),
        "min_bars_used": min_bars,
        "bars": total_bars,
        "note": ("主题 = 至少 3 小节、6 个音、在两处按同型（含移调）出现过的连续片段，"
                 "按「总重复量」排 A/B/C。回归距离 = 上一次陈述结束到下一次开始隔了多少小节。"
                 "`opening` 单独记开头 4 小节的材料有没有再回来。"),
    }
