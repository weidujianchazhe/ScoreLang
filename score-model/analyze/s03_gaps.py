# -*- coding: utf-8 -*-
"""S03-c 缺口清单：把账本里的"落空"和几个结构事实转成**可执行**的改法。

一条缺口必须包含五样，少一样就退化成"找茬"：

1. 位置（哪几小节）；
2. 欠的是什么（承诺 / 缺席 / 断层 / 平淡）；
3. 为什么这是问题（听感上会怎样）；
4. 证据（指回 S02/S03 的具体字段）；
5. **三种改法**（保守 / 中等 / 激进），且改法里的小节数与长度必须来自这张谱的真实数字。

注意：缺口不等于错误。"该来没来"是最强的写法之一，所以每条都只是"这里欠着，你可能想知道"。
"""
from __future__ import annotations

# 缺口严重度只用来排序，不是分数：它由"欠债规模"（占比、小节数）直接换算
KIND_TEXT = {
    "theme_gap": "主题缺席",
    "no_theme": "没有可重复的材料",
    "promise_unkept": "承诺落空",
    "register_gap": "音区断层",
    "ending_flat": "收束平淡",
    "density_flat": "密度过平",
    "peak_early": "峰值偏早",
    "over_repetition": "逐音复读过多",
}


def _gap(kind, span, *, what, why, evidence, fixes, size_bars=None, ratio=None):
    return {
        "kind": kind,
        "kind_text": KIND_TEXT.get(kind, kind),
        "span": span,
        "size_bars": size_bars,
        "ratio": ratio,
        "what": what,
        "why": why,
        "evidence": evidence,
        "fixes": [{"level": lv, "text": tx} for lv, tx in fixes],
    }


def _theme_gaps(themes) -> list:
    out = []
    for t in (themes or {}).get("themes") or []:
        if t["count"] < 2 or t["max_gap_ratio"] < 0.35:
            continue
        g = max(t["gaps"], key=lambda x: x["bars"])
        mid = g["from_bar"] + g["bars"] // 2
        n = max(2, t["length_bars"] // 2)
        out.append(_gap(
            "theme_gap", [g["from_bar"], g["to_bar"]],
            size_bars=g["bars"], ratio=t["max_gap_ratio"],
            what=(f"主题 {t['id']} 在第 {t['first_bar']} 小节立住后，"
                  f"从第 {g['from_bar']} 到第 {g['to_bar']} 小节整整 {g['bars']} 小节没有出现"
                  f"（占曲长 {t['max_gap_ratio']:.0%}）"),
            why=("到第 {0} 小节，听众已经想不起主题 {1} 长什么样——再回来时听起来像新材料，"
                 "而不是「回来了」").format(mid, t["id"]),
            evidence=[f"s03_themes.themes[{t['id']}].gaps",
                      f"length_bars={t['length_bars']}"],
            fixes=[
                ("保守",
                 f"在第 {mid} 小节插 {n} 小节主题 {t['id']} 的截断版：只留右手单音、"
                 f"力度 p、不加左手——只做提醒，不改变段落结构"),
                ("中等",
                 f"把第 {g['to_bar'] - n + 1}–{g['to_bar']} 小节换成主题 {t['id']} 的变奏"
                 f"（时值整体扩一倍，音区不变）——用旧材料填格，结构不动"),
                ("激进",
                 f"把第 {mid} 小节起的 {min(8, g['bars'])} 小节改写成"
                 f"「主题 {t['id']} 的动机 + 新和声」的推进段——让缺席变成发展，"
                 "但要求后文必须再回到完整主题一次"),
            ]))
    return out


def _no_theme(themes) -> list:
    if (themes or {}).get("themes"):
        return []
    return [_gap(
        "no_theme", [1, (themes or {}).get("bars") or 1],
        size_bars=(themes or {}).get("bars"),
        what="全曲没有找到任何「在两处按同型出现、且长度 ≥ 2 小节」的材料",
        why="没有可重复的材料，就没有记忆点：听众听完记不住任何一个片段",
        evidence=["s03_themes.themes = []"],
        fixes=[
            ("保守", "从现有素材里挑 2 小节最像旋律的片段，原样重复一次（不改音，只加一次）"),
            ("中等", "把这 2 小节立成主题，在曲子的 1/3 与 2/3 处各再现一次（可移调，不改节奏）"),
            ("激进", "按「陈述—远离—回来」重排段落：主题在开头 8 小节内立住，"
                     "中段只留动机碎片，末段完整回来"),
        ])]


WHY = {
    "tonal": "结尾悬着，听感是「话没说完就停了」",
    "phrase": "句子收不住，听感是「气不够」",
    "theme": "引出来又扔掉，听众记不住任何东西",
    "dynamic": "上去了没落地，听感是「泄气」",
    "texture": "层加了又退回去，听感是「一直同一个响法」",
}


def _unkept(ledger) -> list:
    out = []
    for it in (ledger or {}).get("items") or []:
        if it["status"] != "unkept":
            continue
        if it["type"] == "theme":
            continue                     # 主题缺席已由 theme_gap 单独处理
        span = [it["opened_at"], it["due_at"] or it["opened_at"]]
        out.append(_gap(
            "promise_unkept", span,
            size_bars=(span[1] - span[0] + 1) if span[1] >= span[0] else None,
            what=it["claim"],
            why=WHY.get(it["type"], "承诺没兑现，听感上会留下一个空"),
            evidence=it["evidence"],
            fixes=[
                ("保守", f"在第 {span[0]} 小节之后补一次最小的兑现（一个和弦 / 一个终止 / 一层音），"
                         "不改其它段落"),
                ("中等", f"把第 {span[0]}–{span[1]} 小节整体重写，让承诺在这段内部兑现"),
                ("激进", "承认它是「故意不兑现」：把前面的铺垫改弱，"
                         "让「没来」听起来是有意的而不是漏的"),
            ]))
    return out


def _register(violations) -> list:
    rows = [v for v in violations or [] if v["code"] == "register_gap"]
    if not rows:
        return []
    v = rows[0]
    lo, hi = v["where"]["between"]
    bar = v["where"]["bar"] or 1
    return [_gap(
        "register_gap", [bar, bar], size_bars=1,
        what=f"第 {bar} 小节附近的音区在 {lo}–{hi} 之间空出 {hi - lo} 半音，中间没有音符",
        why="听感会变成「地下一坨 + 天上一根」，中间真空 = 没有实体感",
        evidence=[f"measures.violations[register_gap] × {len(rows)}"],
        fixes=[
            ("保守", f"在第 {bar} 小节的中声部补 1–2 个长音填住 {lo}–{hi} 的空档"),
            ("中等", "把上层旋律整体下移一个八度，或把低音上移一个八度，两层靠拢"),
            ("激进", "重写这一段的分层：改成三层（低音 / 内声部 / 旋律），内声部下限取"
                     "「左手顶音 +3」"),
        ])]


def _ending(ending, piece) -> list:
    if not ending or (ending.get("instruments") or 0) < 2:
        return []
    if (ending.get("stagger_ratio") or 0) > 0.005:
        return []
    return [_gap(
        "ending_flat", [piece.get("bars") or 1, piece.get("bars") or 1], size_bars=1,
        what=(f"{ending['instruments']} 个声部在同一刻结束"
              f"（错落 {ending['stagger_units']} 单位 = 曲长的 0%）"),
        why="所有声部同时收，听感是「一起关掉」而不是「散场」",
        evidence=["facts.ending.stagger_ratio = 0"],
        fixes=[
            ("保守", "让低音比旋律晚 1 拍放开（只改时值，不改音）"),
            ("中等", "末和弦改成琶音散开，低音先落、高音后落，跨度 ≥ 2 拍"),
            ("激进", "尾奏加 2 小节：主题动机的碎片逐渐消失，最后一个音单独挂着"),
        ])]


def _density(facts, piece) -> list:
    d = facts.get("density") or {}
    bars = piece.get("bars") or 0
    if bars < 32 or (d.get("cv") or 1) >= 0.15:
        return []
    return [_gap(
        "density_flat", [1, bars], size_bars=bars, ratio=d.get("cv"),
        what=f"每小节音数的变异系数只有 {d['cv']}（{d['min']}–{d['max']} 音）",
        why="疏密几乎不变，听感是「一直一样满」，没有留白也没有爆发",
        evidence=["facts.density.cv"],
        fixes=[
            ("保守", "挑 4 小节把音数砍掉一半（删内声部，保留旋律与低音）"),
            ("中等", "把全曲密度排成「疏—密—疏」：中段整体加厚，首尾各留 8 小节薄织体"),
            ("激进", "重排段落密度曲线，让峰值落在后 1/3，并在峰值前 8 小节单调上升"),
        ])]


def _peak(facts) -> list:
    s = facts.get("sections") or {}
    if (s.get("count") or 0) < 4:
        return []
    at = s.get("tension_peak_at")
    if at is None or at >= 0.45:
        return []
    return [_gap(
        "peak_early", [1, facts["piece"]["bars"]], ratio=at,
        what=f"张力峰值出现在曲长的 {at:.0%} 处，后半没有更高点",
        why="最用力的时候太早，后面全是下坡——听众会觉得「后面泄了」",
        evidence=["facts.sections.tension_peak_at"],
        fixes=[
            ("保守", "在峰值之后压 8 小节（减一层内声部），让后面的同一素材听起来是重新开始"),
            ("中等", "把峰值段整体后移：用模进在末段前再造一次更高的点"),
            ("激进", "重排段落顺序，让最强的一段落在后 1/3，并把主题放回那里"),
        ])]


def _over_rep(facts) -> list:
    r = facts.get("repetition") or {}
    ratio = r.get("verbatim_bar_ratio") or 0
    if ratio < 0.25:
        return []
    return [_gap(
        "over_repetition", [1, facts["piece"]["bars"]], ratio=ratio,
        what=f"逐音完全相同的小节占 {ratio:.0%}，最长一段原样说了 {r.get('theme_statements')} 遍",
        why="原样复读超过 2 遍就不再有信息量，听众会滑过去",
        evidence=["facts.repetition.verbatim_bar_ratio"],
        fixes=[
            ("保守", "第二次复读时只改一层：旋律不变，左手换音型"),
            ("中等", "把第二次复读移调（+2 或 +5 半音），织体不变"),
            ("激进", "把第二次复读改成变奏：保留节奏骨架，旋律加装饰或改音区"),
        ])]


def build(*, themes, ledger, facts, violations, ending) -> dict:
    gaps = []
    gaps += _theme_gaps(themes)
    gaps += _no_theme(themes)
    gaps += _unkept(ledger)
    gaps += _register(violations)
    gaps += _ending(ending, facts.get("piece") or {})
    gaps += _density(facts, facts.get("piece") or {})
    gaps += _peak(facts)
    gaps += _over_rep(facts)

    # 排序：只按"欠债规模"（占比/小节数）从大到小，不用加权总分
    def size(g):
        return (g.get("ratio") or 0) * 100 + (g.get("size_bars") or 0) / 100
    gaps.sort(key=lambda g: -size(g))
    for i, g in enumerate(gaps, 1):
        g["id"] = f"G{i:02d}"

    return {
        "gaps": gaps,
        "counts": {k: sum(1 for g in gaps if g["kind"] == k)
                   for k in {g["kind"] for g in gaps}},
        "note": ("缺口 ≠ 错误。「该来没来」是最强的写法之一，"
                 "所以每条都只是「这里欠着，你可能想知道」。"
                 "改法按保守度排：保守只动一处，中等动一个段落，激进而动结构。"),
    }
