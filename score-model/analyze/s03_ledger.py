# -*- coding: utf-8 -*-
"""S03-b 承诺账本：一首曲子在谱面上开了哪些欠条、兑现了哪些。

为什么用"承诺"而不是"期待"：期待是听者的心理状态，谱面上没有，核对不了；
承诺是**写在谱面上的条款**（属和弦、乐句长度、主题陈述、密度递增），每条都能指到小节。
能核对才能改。

五类承诺 × 六种状态。`due`（应兑现的小节）全部取自 S02 现成字段，不靠猜：

| 承诺 | due 的依据 |
|---|---|
| 调性 | 终止候选的位置 / 曲末 |
| 乐句 | 前序句长的中位数 |
| 素材 | 不设 due，只算回归距离 |
| 力度 | 密度上升段的末端 + 1 |
| 织体 | 段级声部数最大值的落点 |

状态：
`on_time` 如期 / `early` 提前收 / `over` 超额 / `deferred` 推迟 / `unkept` 落空 /
`not_established` 根本没开这张欠条（是风格，不是缺陷）。
"""
from __future__ import annotations

import s02_relation as rel

STATE_TEXT = {
    "on_time": "如期兑现",
    "early": "提前收",
    "over": "超额兑现",
    "deferred": "推迟兑现",
    "unkept": "落空",
    "not_established": "未建立",
}

TYPE_TEXT = {
    "tonal": "调性",
    "phrase": "乐句",
    "theme": "素材",
    "dynamic": "力度",
    "texture": "织体",
}


def _item(pid, typ, *, opened, due, settled, status, claim, evidence, bars=None):
    return {
        "id": pid,
        "type": typ,
        "type_text": TYPE_TEXT.get(typ, typ),
        "opened_at": opened,
        "due_at": due,
        "settled_at": settled,
        "status": status,
        "status_text": STATE_TEXT.get(status, status),
        "bars": bars,
        "claim": claim,
        "evidence": evidence,
    }


# ── 1. 调性承诺 ──────────────────────────────────────────


def _tonal(score, payload, facts) -> list:
    secs = payload.get("sections") or []
    cads = facts["relations"].get("cadence_candidates") or []
    ev = ["facts.relations.cadence_candidates"]
    if not cads:
        # 没有"段末长音 + 低音四五度"的终止候选时，退一步只看**曲末低音落在哪个音级**。
        # 只判音级，不做和声分析——这一条判的是"收在主音上还是悬在别处"，不是"和声对不对"。
        # 主音取三处之一：调号的主音、关系小调、全曲低音用得最多的音级
        #（MIDI 导入常常没有调号，只信调号会误判）。
        bass = {}
        for n in score.notes:
            if n.pitch.semitone is None:
                continue
            bass.setdefault(n.onset, []).append(n)
        if not bass:
            return []
        low = []
        for _t, group in bass.items():
            low.append(min(group, key=lambda x: x.pitch.semitone))
        hist = {}
        for n in low:
            pc = n.pitch.semitone % 12
            hist[pc] = hist.get(pc, 0) + max(1, n.duration)
        used = max(hist, key=lambda k: hist[k]) if hist else 0

        last_bar_onset = max(n.onset for n in score.notes)
        tail = [n for n in low if n.onset >= last_bar_onset - 1]
        pc = (min(tail, key=lambda n: n.pitch.semitone).pitch.semitone % 12
              if tail else used)
        fifths = int(facts["piece"].get("key_fifths") or 0)
        major = (7 * fifths) % 12
        minor = (major + 9) % 12
        if pc in (major, minor, used):
            hits = []
            if pc == major:
                hits.append(f"调号主音 {major}")
            if pc == minor:
                hits.append(f"关系小调 {minor}")
            if pc == used:
                hits.append(f"全曲低音重心 {used}")
            return [_item("", "tonal", opened=int(secs[-1]["start_bar"]) if secs else None,
                          due=int(secs[-1]["end_bar"]) if secs else None,
                          settled=int(secs[-1]["end_bar"]) if secs else None,
                          status="on_time",
                          claim=(f"曲末低音落在音级 {pc}，与 {'/'.join(hits)} 一致"
                                 "——收住了（只判音级，未做和声分析）"),
                          evidence=ev + ["= []", f"final_bass_pc={pc}",
                                         f"bass_centroid_pc={used}"])]
        return [_item("", "tonal", opened=int(secs[-1]["start_bar"]) if secs else None,
                      due=int(secs[-1]["end_bar"]) if secs else None, settled=None,
                      status="unkept",
                      claim=(f"曲末低音落在音级 {pc}，既不是调号 {fifths:+d} 的主音"
                             f"（{major}）/关系小调（{minor}），也不是全曲低音重心"
                             f"（{used}）——收束悬着"),
                      evidence=ev + ["= []", f"final_bass_pc={pc}",
                                     f"bass_centroid_pc={used}"])]

    items = []
    last = secs[-1] if secs else None
    for c in cads:
        items.append(_item("", "tonal",
                           opened=max(1, c["bar"] - 2), due=c["bar"], settled=c["bar"],
                           status="on_time",
                           claim=(f"{c['section']} 段末低音 {c['bass_interval']:+d} 度走到长音，"
                                  f"属→主如期落地"),
                           evidence=ev + [f"bass_interval={c['bass_interval']}",
                                          f"length_bars={c['length_bars']}"]))
    if last:
        end = int(last["end_bar"])
        near = [c for c in cads if abs(c["bar"] - end) <= 2]
        if not near:
            items.append(_item("", "tonal", opened=end - 4, due=end, settled=None,
                               status="unkept",
                               claim=f"曲末（第 {end} 小节）没有出现终止：话没有说完就结束了",
                               evidence=ev + [f"末段 {last['id']} 无 cadence"]))
    return items


# ── 2. 乐句承诺 ──────────────────────────────────────────


def _phrase(payload) -> list:
    ph = payload.get("phrases") or []
    if len(ph) < 3:
        return [_item("", "phrase", opened=None, due=None, settled=None,
                      status="not_established",
                      claim="乐句数不足 3，无法建立「句该多长」的规律",
                      evidence=[f"phrases={len(ph)}"])]
    items = []
    lens = [int(p["end_bar"]) - int(p["start_bar"]) + 1 for p in ph]
    for i in range(2, len(ph)):
        prev = sorted(lens[:i])
        norm = prev[len(prev) // 2] or 1
        act = lens[i]
        # 前几句长度本身不稳（CV 大）就没有"该多长"这回事，别硬判
        if len(prev) >= 2 and rel._std(prev) / (rel._mean(prev) or 1) > 0.45:
            continue
        if abs(act - norm) <= 2:
            continue
        if act > norm + 1:
            st = "deferred"
        else:
            st = "early"
        items.append(_item("", "phrase",
                           opened=int(ph[i]["start_bar"]),
                           due=int(ph[i]["start_bar"]) + norm - 1,
                           settled=int(ph[i]["end_bar"]),
                           status=st, bars=act,
                           claim=(f"{ph[i]['id']} 承诺按前 {i} 句的中位长度 {norm} 小节收束，"
                                  f"实际 {act} 小节"),
                           evidence=[f"phrase_lengths={lens}", f"median_prev={norm}"]))
    return items


# ── 3. 素材承诺 ──────────────────────────────────────────


def _theme(themes) -> list:
    if not themes.get("themes"):
        return [_item("", "theme", opened=None, due=None, settled=None,
                      status="not_established",
                      claim="没有找到「至少 3 小节、6 个音、在两处同型出现」的材料——"
                            "全曲没有可被记住的主题",
                      evidence=["s03_themes.themes = []"])]
    items = []
    for t in themes["themes"]:
        st = t["statements"]
        first = st[0]["bar"]
        if t["count"] < 2:
            items.append(_item("", "theme", opened=first, due=None, settled=None,
                               status="unkept",
                               claim=f"主题 {t['id']} 只在第 {first} 小节说过一次，再没回来",
                               evidence=[f"theme.{t['id']}.count=1"]))
            continue
        gap = t["max_gap_bars"]
        status = "deferred" if t["max_gap_ratio"] >= 0.35 else "on_time"
        items.append(_item("", "theme",
                           opened=first, due=first + t["length_bars"] + 8,
                           settled=st[1]["bar"], status=status,
                           claim=(f"主题 {t['id']} 在第 {first} 小节立住，第 {st[-1]['bar']} 小节最后一次回来；"
                                  f"最长缺席 {gap} 小节（曲长 {t['max_gap_ratio']:.0%}）"),
                           evidence=[f"theme.{t['id']}.statements",
                                     f"max_gap_bars={gap}"]))
    op = themes.get("opening") or {}
    if op and not op.get("returned") and not themes.get("themes"):
        items.append(_item("", "theme", opened=1, due=None, settled=None,
                           status="unkept",
                           claim=(f"开头 {op['bars']} 小节立的材料（第 1–{op['bars']} 小节）"
                                  "后文一次都没有出现，全曲也没有别的重复材料"),
                           evidence=["s03_themes.opening.returned = False"]))
    return items


# ── 4. 力度承诺 ──────────────────────────────────────────


def _dynamic(facts) -> list:
    per = facts["density"].get("per_bar") or []
    if len(per) < 12:
        return []
    runs = []
    start = 0
    for i in range(1, len(per)):
        if per[i] >= per[i - 1]:
            continue
        if i - start >= 5:
            net = per[i - 1] - per[start]
            if per[start] > 0 and net >= per[start] * 0.3:
                runs.append((start, i - 1, net))
        start = i
    if not runs:
        return []
    runs.sort(key=lambda r: -r[2])
    items = []
    for a, b, net in runs[:2]:
        peak = max(per[a:b + 1])
        after = per[b + 1:b + 9]
        hit = next((i for i, v in enumerate(after) if v >= peak * 1.1), None)
        low = next((i for i, v in enumerate(after) if v < per[a]), None)
        if hit is not None:
            st, settled = "on_time", b + 1 + hit + 1
        elif low is not None:
            st, settled = "unkept", None
        else:
            st, settled = "deferred", None
        items.append(_item("", "dynamic", opened=a + 1, due=b + 2, settled=settled,
                           status=st, bars=b - a + 1,
                           claim=(f"第 {a + 1}–{b + 1} 小节密度从 {per[a]} 单调升到 {per[b]}，"
                                  f"承诺「后面要有落地」"),
                           evidence=[f"facts.density.per_bar[{a}:{b + 1}]",
                                     f"net_rise={net}"]))
    return items


# ── 5. 织体承诺 ──────────────────────────────────────────


def _texture(score, payload, facts) -> list:
    secs = payload.get("sections") or []
    bar = rel._bar_units(score)
    lines = rel._lines(score)
    # 只有两条线的钢琴谱没有"织体"这一维，硬判会变成噪音
    if len(secs) < 3 or len(lines) < 3:
        return []
    per_bar = {}
    for (inst, voice), notes in lines.items():
        for b in {n.onset // bar + 1 for n in notes}:
            per_bar.setdefault(b, set()).add(f"{inst}|{voice}")
    counts = []
    for s in secs:
        vals = [len(per_bar.get(b, ())) for b in range(int(s["start_bar"]),
                                                      int(s["end_bar"]) + 1)]
        counts.append(round(rel._mean(vals) or 0, 2))
    if not counts:
        return []
    mx = max(counts)
    at = counts.index(mx)
    if mx - min(counts) < 1.0:
        return [_item("", "texture", opened=None, due=None, settled=None,
                      status="not_established",
                      claim=(f"各段声部数几乎一样（{min(counts)}–{mx}），"
                             "织体自始至终没变过——这是一种写法，不是漏"),
                      evidence=[f"per_section_lines={counts}"])]
    if at < len(counts) / 2:
        # 欠条开在"最厚那段结束"之后：从那一刻起承诺"还要更厚"，到曲末都没兑现
        return [_item("", "texture", opened=int(secs[at]["end_bar"]),
                      due=int(secs[-1]["end_bar"]), settled=None,
                      status="unkept",
                      claim=(f"全曲最厚的一段是 {secs[at]['id']}（第 {secs[at]['start_bar']}–"
                             f"{secs[at]['end_bar']} 小节，{mx} 层），落在前半；后面没有更厚的"
                             "——加了层又退回去，织体的承诺没走到底"),
                      evidence=[f"per_section_lines={counts}"])]
    return [_item("", "texture", opened=int(secs[0]["end_bar"]), due=int(secs[at]["start_bar"]),
                  settled=int(secs[at]["start_bar"]), status="on_time",
                  claim=f"最厚的一段在 {secs[at]['id']}（{mx} 层），落在后半，织体一路加上去",
                  evidence=[f"per_section_lines={counts}"])]


# ── 汇总 ─────────────────────────────────────────────────


def build(score, *, payload, themes) -> dict:
    facts = payload["measures"]["facts"]
    items = []
    items += _tonal(score, payload, facts)
    items += _phrase(payload)
    items += _theme(themes or {})
    items += _dynamic(facts)
    items += _texture(score, payload, facts)

    for i, it in enumerate(items, 1):
        it["id"] = f"L{i:03d}"

    counts = {}
    for it in items:
        counts[it["status"]] = counts.get(it["status"], 0) + 1
    by_type = {}
    for it in items:
        by_type[it["type"]] = by_type.get(it["type"], 0) + 1

    return {
        "items": items,
        "counts": counts,
        "by_type": by_type,
        "unkept": [it["id"] for it in items if it["status"] == "unkept"],
        "note": ("每条都是一张欠条：opened_at 是开欠条的小节，due_at 是应兑现，"
                 "settled_at 是实际兑现。unkept 是「到曲末都没兑现」，是缺口候选；"
                 "not_established 是「根本没开这张欠条」，是风格选择——两者不能混。"),
    }
