# -*- coding: utf-8 -*-
"""S03-d 读解文本：把主题档案 / 账本 / 缺口翻译成一篇人能读、模型能用的 markdown。

这一篇是 S03 的成品。判据只有一条：**每个数字都能指到小节**，
读完之后知道"这曲子是什么、欠了什么、从哪儿下手"。

段落修辞用封闭九词表（陈述 / 重复强调 / 积累 / 爆发 / 悬置 / 转折 / 回归 / 消解 / 过门）：
开放形容词模型无法据此决策，封闭动作才能问"这段是哪一个、下段该接哪一个"。
"""
from __future__ import annotations

MOVES = ["陈述", "重复强调", "积累", "爆发", "悬置", "转折", "回归", "消解", "过门"]


def _median(v):
    s = sorted(v)
    if not s:
        return 0
    k = len(s) // 2
    return s[k] if len(s) % 2 else (s[k - 1] + s[k]) / 2.0


def moves(sections, themes) -> list:
    """给每一段贴一个修辞动作（封闭词表），并给出依据。"""
    if not sections:
        return []
    dens = [float((s.get("features") or {}).get("density") or 0) for s in sections]
    tens = [float((s.get("features") or {}).get("v_tension_mean") or 0) for s in sections]
    cent = [float((s.get("features") or {}).get("centroid") or 0) for s in sections]
    dmed = _median(dens)

    out = []
    main = (themes or {}).get("main")
    # 主题的"回归"= 非首次陈述；首次陈述叫"陈述"，不叫"回归"
    returns = {}
    for t in (themes or {}).get("themes") or []:
        for i, st in enumerate(t["statements"]):
            if i == 0:
                continue
            for b in range(st["bar"], st["bar"] + st["bars"]):
                returns[b] = t["id"]

    for i, s in enumerate(sections):
        a, b = int(s["start_bar"]), int(s["end_bar"])
        lens = b - a + 1
        back = {tid for bar, tid in returns.items() if a <= bar <= b}
        prev = i - 1
        mv, why = "陈述", "新素材，密度接近中位"
        if lens <= 4 and dens[i] < dmed * 0.6:
            mv, why = "过门", f"只有 {lens} 小节、密度 {dens[i]:.0f} 低于中位 {dmed:.0f}"
        elif i > 0 and back and (main in back or len(back) == 1):
            tid = main if main in back else sorted(back)[0]
            mv, why = "回归", f"主题 {tid} 的非首次陈述落在这一段里"
        elif dens[i] >= max(dens) and dens[i] >= 8 and tens[i] >= _median(tens):
            mv, why = "爆发", f"密度最高（{dens[i]:.0f}），张力 {tens[i]:.2f}"
        elif prev >= 0 and dens[i] > dens[prev] and cent[i] >= cent[prev]:
            mv, why = ("积累", f"密度 {dens[prev]:.0f}→{dens[i]:.0f}、"
                              f"音区重心 {cent[prev]:.0f}→{cent[i]:.0f} 同时上行")
        elif dens[i] < dmed * 0.75 and tens[i] >= tens[prev]:
            mv, why = "悬置", f"密度降到 {dens[i]:.0f}，张力还挂在 {tens[i]:.2f}"
        elif prev >= 0 and abs(cent[i] - cent[prev]) >= 3:
            mv, why = "转折", f"音区重心跳了 {cent[i] - cent[prev]:+.0f} 半音"
        elif prev >= 0 and abs(dens[i] - dens[prev]) / max(1.0, dens[prev]) < 0.06 \
                and abs(cent[i] - cent[prev]) < 1:
            mv, why = "重复强调", f"密度与音区都和上一段一样（{dens[i]:.0f} 音/小节，重心 {cent[i]:.0f}）"
        elif i == len(sections) - 1 and prev >= 0 and dens[i] < dens[prev]:
            mv, why = "消解", f"末段密度回落（{dens[prev]:.0f}→{dens[i]:.0f}）"
        out.append({"id": s["id"], "span": [a, b], "move": mv, "why": why})
    return out


def _one_line(piece, themes, ledger, gaps) -> str:
    t = ((themes or {}).get("themes") or [None])[0]
    parts = []
    if t:
        tail = ""
        if t["count"] >= 2:
            tail = (f"，第 {t['last_bar']} 小节最后一次回来，"
                    f"中间最长缺席 {t['max_gap_bars']} 小节（曲长 {t['max_gap_ratio']:.0%}）")
        parts.append(f"主线是主题 {t['id']}（{t['length_bars']} 小节）："
                     f"第 {t['first_bar']} 小节立住，共 {t['count']} 次陈述{tail}")
    else:
        parts.append("全曲没有在两处同型出现的材料——记忆点不落在任何具体片段上")
    items = (ledger or {}).get("items") or []
    unk = (ledger or {}).get("counts", {}).get("unkept", 0)
    if items:
        if unk:
            parts.append(f"{len(items)} 张欠条里有 {unk} 张到曲末没兑现")
        else:
            parts.append(f"{len(items)} 张欠条没有一张落空，问题更可能在材料与结构上")
    if gaps:
        head = gaps[0]
        a, b = head["span"]
        where = f"第 {a}–{b} 小节" if a != b else f"第 {a} 小节"
        parts.append(f"最要紧的一处是「{head['kind_text']}」（{where}）")
    return "；".join(parts) + "。"


def render(*, name, piece, themes, ledger, gaps, sections, violations) -> str:
    L = []
    title = name.replace("_", " ").strip() or "未命名"
    L.append(f"# 曲谱读解 · {title}")
    L.append("")
    L.append(f"规模：{piece.get('bars')} 小节 · {piece.get('notes')} 音 · "
             f"{piece.get('instruments')} 件乐器 · "
             f"{piece.get('meter')[0]}/{piece.get('meter')[1]} 拍 · "
             f"调号 {piece.get('key_fifths', 0):+d}")
    L.append("")
    L.append("## 一句话")
    L.append("")
    L.append(_one_line(piece, themes, ledger, gaps))
    L.append("")

    # 素材档案
    L.append("## 素材档案")
    L.append("")
    th = (themes or {}).get("themes") or []
    if th:
        L.append("| 主题 | 线 | 签名 | 长度 | 出现 | 首末 | 最长缺席 | 状态 |")
        L.append("|---|---|---|---|---|---|---|---|")
        st_text = {"returned": "正常回来", "returned_late": "回来得太晚",
                   "repeated_verbatim": "原样复读", "introduced_only": "只出现一次"}
        for t in th:
            L.append(f"| {t['id']} | {t['line'].replace('|', '/')} | {t['signature']} "
                     f"| {t['length_bars']} 小节 "
                     f"| {t['count']} 次 | {t['first_bar']}–{t['last_bar']} "
                     f"| {t['max_gap_bars']} 小节（{t['max_gap_ratio']:.0%}） "
                     f"| {st_text.get(t['status'], t['status'])} |")
    else:
        L.append("没有找到可重复的材料（至少要 2 小节、6 个音、在两处同型出现）。")
    op = (themes or {}).get("opening") or {}
    if op:
        L.append("")
        L.append(f"开头的材料（第 1–{op['bars']} 小节，线 {op['line'].replace('|', '/')}）"
                 + (f"在第 {op['at']} 小节原样回来。" if op.get("returned")
                    else "后文没有原样回来。"))
    L.append("")

    # 段落修辞
    L.append("## 段落修辞")
    L.append("")
    mv = moves(sections, themes)
    if mv:
        L.append("| 段 | 小节 | 动作 | 依据 |")
        L.append("|---|---|---|---|")
        for m in mv:
            L.append(f"| {m['id']} | {m['span'][0]}–{m['span'][1]} | {m['move']} | {m['why']} |")
        L.append("")
        L.append("动作序列：" + " → ".join(m["move"] for m in mv))
    else:
        L.append("（没有分段结果）")
    L.append("")

    # 承诺账本
    L.append("## 承诺账本")
    L.append("")
    items = (ledger or {}).get("items") or []
    if items:
        L.append("| # | 类型 | 开欠条 | 应兑现 | 兑现 | 状态 | 内容 |")
        L.append("|---|---|---|---|---|---|---|")
        for it in items:
            o = it["opened_at"] if it["opened_at"] is not None else "—"
            d = it["due_at"] if it["due_at"] is not None else "—"
            s = it["settled_at"] if it["settled_at"] is not None else "—"
            L.append(f"| {it['id']} | {it['type_text']} | {o} | {d} | {s} "
                     f"| {it['status_text']} | {it['claim']} |")
    else:
        L.append("（没有可结算的承诺）")
    L.append("")

    # 缺口清单
    L.append("## 缺口清单（改的依据）")
    L.append("")
    if not gaps:
        L.append("这一遍没有发现明显缺口。")
    for g in gaps:
        span = f"第 {g['span'][0]}–{g['span'][1]} 小节" if g["span"][0] != g["span"][1] \
            else f"第 {g['span'][0]} 小节"
        L.append(f"### {g['id']} {g['kind_text']}（{span}）")
        L.append("")
        L.append(f"- **是什么**：{g['what']}")
        L.append(f"- **为什么是问题**：{g['why']}")
        L.append(f"- **证据**：{('、'.join(g['evidence']))}")
        for f in g["fixes"]:
            L.append(f"  - {f['level']}：{f['text']}")
        L.append("")

    # 约束违反（与缺口分开：那是谱面自相矛盾，不是风格问题）
    vio = [v for v in violations or [] if v["code"] in ("register_gap", "hand_stretch")]
    L.append("## 附：谱面自相矛盾（不是风格问题）")
    L.append("")
    if vio:
        codes = {}
        for v in vio:
            codes[v["code"]] = codes.get(v["code"], 0) + 1
        L.append("| 类 | 处数 | 说明 |")
        L.append("|---|---|---|")
        for k, n in codes.items():
            L.append(f"| {k} | {n} | {vio[0]['why'] if vio[0]['code'] == k else ''} |")
    else:
        L.append("没有。")
    L.append("")
    L.append("---")
    L.append("")
    L.append("这份读解不含任何分数：它只说「想干什么、干到了没有、欠了什么」。"
             "好不好听仍然只能靠耳朵和人类偏好。")
    return "\n".join(L) + "\n"
