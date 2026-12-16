# -*- coding: utf-8 -*-
"""渲染计划（RenderPlan）：MS 曲谱 → **与引擎无关**的「要听见什么」。

为什么要有这一层
----------------
曲谱是"怎么写"，渲染器要的是"怎么发声"。中间如果直接对接某个引擎，
换引擎就得改曲谱、丢语义。RenderPlan 是唯一的中间契约：

    曲谱（MS） → RenderPlan → 匹配渲染器 → 适配器 → 出声 → 母带 → 验收

RenderPlan 只描述声音事实，不出现任何引擎名、命令行或采样库：
  · 每条轨：角色（instrument / vocal）、乐器类型、GM program、音域、复音
  · 每个音：起止、半音、力度、激励方式、止音方式
  · 演奏语义：踏板段、控制曲线、转折音头
  · 人声：逐字音节 + **逐段**（声母/介音/主元音/韵尾）时间、声调、binding、turn

两条路径共用本计划；分叉只发生在"适配"和"出声"两步。

单位约定（与 MS 一致）
  · 时间：微秒（`onset_us` / `release_us`），另给 `dur_us`
  · 力度：千分比（1000 = 中性）；`velocity` 是折算后的 MIDI 力度，仅供适配器参考
  · 音高：`semitone` 是权威值；`pitch` 是可读名（C4 / F#3）
"""
from __future__ import annotations

import hashlib
import json
from heapq import heappop, heappush

import ms_events as ev
import ms_semantics as sem

PLAN_VERSION = 1

# 需求严重度：决定"没有渲染器支持"时是阻塞还是可降级
SEV_STRUCTURAL = "structural"   # 兑现不了 = 出来的不是这首曲子（音色/语言/复音/段级时序）
SEV_AUDIBLE = "audible"         # 听得出差别，但结构仍然成立（踏板、力度曲线、音头）
SEV_COSMETIC = "cosmetic"       # 细节损失（音色明暗、激励方式、声调微差）

SEVERITY_ORDER = {SEV_STRUCTURAL: 0, SEV_AUDIBLE: 1, SEV_COSMETIC: 2}

_PITCH_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")


# ══════════════════════════════════════════════════════════════════
# 小工具
# ══════════════════════════════════════════════════════════════════

def pitch_name(semitone: int) -> str:
    """半音 → 可读音名（C4 = 60）。"""
    s = int(semitone)
    return f"{_PITCH_NAMES[s % 12]}{s // 12 - 1}"


def velocity_of(permille: int | None) -> int:
    """千分比 → MIDI 力度（`permille × 64 / 1000`，与 ms_midi 同口径）。"""
    if permille is None:
        return 64
    return max(1, min(127, int(round(int(permille) * 64 / 1000.0))))


def _instrument_registry():
    try:
        import ms_instruments  # type: ignore
        return ms_instruments
    except Exception:
        return None


def _resolve_instrument(type_code: str, subtype: str | None) -> dict:
    reg = _instrument_registry()
    if reg is not None:
        try:
            return dict(reg.resolve(type_code, subtype))
        except Exception:
            pass
    return {"type_code": type_code, "subtype": subtype, "family": None,
            "category": "pitched", "program": None, "range": (0, 127),
            "poly": 1, "pedals": (),
            "constraints": {"max_polyphony": 1}}


def _note_end(e) -> int:
    if e.release_us is not None:
        return int(e.release_us)
    return int(e.onset_us)


POLY_TOL_US = 10_000          # 10ms 以内的"重叠"是取整/连奏误差，不算复音


def max_polyphony(notes: list[dict]) -> int:
    """同时发声的最大音数（按 [onset, end) 扫描，含 10ms 容差）。

    容差不是偷懒：相邻音常有 1µs 级的首尾相接（导出的取整误差），
    把它算成二声部会让单声部人声被判"复音不足"而错误阻塞。
    """
    span = sorted((int(n["onset_us"]), int(n["_end_us"])) for n in notes)
    heap: list[int] = []
    best = 0
    for start, end in span:
        while heap and heap[0] <= start + POLY_TOL_US:
            heappop(heap)
        heappush(heap, end)
        best = max(best, len(heap))
    return best


def _curve_severity(param: str) -> str:
    if param in ("dynamics",):
        return SEV_AUDIBLE
    if param in ("brightness",):
        return SEV_COSMETIC
    if param in ("pitch_cents",):
        return SEV_AUDIBLE
    return SEV_COSMETIC


def _canonical(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(plan: dict) -> str:
    """计划内容摘要（不含来源路径，便于跨机比较）。"""
    body = {k: v for k, v in plan.items() if k not in ("source", "digest")}
    return "sha256:" + hashlib.sha256(_canonical(body).encode("utf-8")).hexdigest()[:16]


# ══════════════════════════════════════════════════════════════════
# 1. 单轨：音符 / 踏板 / 曲线 / 转折
# ══════════════════════════════════════════════════════════════════

def _event_row(e, open_end_us: int) -> dict:
    d = e.dynamics
    permille = d.permille if d.state == sem.VALUE and d.permille is not None else None
    end = _note_end(e) if e.release_us is not None else int(open_end_us)
    return {
        "id": e.id,
        "onset_us": int(e.onset_us),
        "dur_us": max(0, end - int(e.onset_us)),
        "end_us": end,
        "open": e.release_us is None,
        "semitone": int(e.pitch.semitone),
        "pitch": pitch_name(e.pitch.semitone),
        "permille": permille,
        "dynamics_state": d.state,
        "velocity": velocity_of(permille),
        "excitation": e.excitation_type,
        "grace": bool(e.is_grace),
        "off_kind": e.off_kind,
        "off_ramp_us": int(e.off_ramp_us or 0),
        "release_state": e.release_state,
        "_end_us": end,          # 内部排序用，输出前删除
    }


def _pedal_row(p) -> dict:
    return {
        "id": p.id,
        "kind": p.kind,
        "start_us": int(p.start_us),
        "end_us": None if p.end_us is None else int(p.end_us),
        "depth_permille": int(p.depth_permille),
        "scope": p.scope,
        "targets": list(p.targets) if p.targets else None,
    }


def _curve_row(c) -> dict:
    return {
        "param": c.param,
        "time_us": int(c.time_us),
        "value": int(c.value),
        "ramp": int(c.ramp),
    }


def _turn_row(t) -> dict:
    return {
        "event_id": t.event_id,
        "kind": t.kind,
        "strength": int(t.strength),
        "seg_index": t.seg_index,
    }


# ══════════════════════════════════════════════════════════════════
# 2. 人声：音节与段
# ══════════════════════════════════════════════════════════════════

def _normalize_vocal(syllables: list, issues: list, track_id: str) -> None:
    """把旧数据里的两种常见偏差收敛成规范形态（就地修改，并留痕）。

    ① `index` 按全曲递增（旧导入器）→ 按音节内顺序重排为 0..n-1；
    ② 一个 binding 串了整首歌的不同字 → 不能当拖腔。判据：同组后续音节的文本
       必须是首音节文本的**后缀**（`ch+ang` → `ang`，或整字重复）；
       否则拆成各自独立的 binding，按"绑定未按字拆分"告警。
    """
    fixed = 0
    sample = ""
    for syl in syllables:
        idx = [s["index"] for s in syl["segments"]]
        if idx != list(range(len(idx))):
            for k, s in enumerate(syl["segments"]):
                s["index"] = k
            fixed += 1
            sample = sample or f"{syl['event_id']} index {idx}"
    if fixed:
        issues.append(_issue(
            "warn", "segment-index-normalized",
            f"{track_id} 有 {fixed} 个音节的 index 不是音节内序号（如 {sample}），已重排"))

    groups: dict = {}
    for syl in syllables:
        groups.setdefault(syl["binding_id"], []).append(syl)
    for bind, group in groups.items():
        if len(group) < 2:
            continue
        group.sort(key=lambda s: s["onset_us"])
        head = group[0]["text"]
        is_melisma = all(s["text"] == head or head.endswith(s["text"])
                         for s in group[1:])
        if is_melisma:
            for s in group:
                s["melisma"] = True
        else:
            for s in group:
                s["binding_id"] = f"{bind}-x{s['event_id']}"
                s["melisma"] = False
            issues.append(_issue(
                "warn", "binding-not-per-syllable",
                f"{track_id} 的 {bind} 覆盖 {len(group)} 个不同字（{head}…），"
                f"已按独立音节处理"))


def _syllables(rows: list, note: dict) -> dict:
    """一个音的段 → 一个音节（字）的结构。

    段是文件里的单位；音节是"唱出来的一个字"。拖腔时同一个 binding 会跨多个音，
    每个音各有一个音节行，靠 `binding_id` 串起来。
    """
    rows = sorted(rows, key=lambda r: (int(r.index), r.kind))
    segs = []
    for r in rows:
        st = int(getattr(r, "onset_us", 0) or 0)
        en = int(getattr(r, "release_us", 0) or 0)
        segs.append({
            "index": int(r.index),
            "kind": r.kind,
            "text": r.text,
            "onset_us": st,
            "dur_us": max(0, en - st),
            "tone": int(r.tone or 0),
            "turn": int(getattr(r, "turn", 0) or 0),
        })
    tone = next((s["tone"] for s in segs if s["tone"]), 0)
    binding = rows[0].binding_id or rows[0].structure_id
    return {
        "event_id": note["id"],
        "binding_id": binding,
        "text": "".join(s["text"] for s in segs),
        "tone": tone,
        "turn": int(getattr(rows[0], "turn", 0) or 0),
        "language": rows[0].lang or "zh",
        "onset_us": note["onset_us"],
        "dur_us": note["dur_us"],
        "segments": segs,
        "segment_timing": len(segs) > 1,
        "melisma": False,
        "has_initial": any(s["kind"] == "initial" for s in segs),
        "has_medial": any(s["kind"] == "medial" for s in segs),
        "has_coda": any(s["kind"] == "coda" for s in segs),
    }


# ══════════════════════════════════════════════════════════════════
# 3. 需求汇总
# ══════════════════════════════════════════════════════════════════

def _add(reqs: list, token: str, severity: str, detail: str) -> None:
    if any(r["token"] == token for r in reqs):
        hit = next(r for r in reqs if r["token"] == token)
        if detail not in hit["detail"]:
            hit["detail"] = f"{hit['detail']}；{detail}" if hit["detail"] else detail
        # 取更严的严重度
        if SEVERITY_ORDER[severity] < SEVERITY_ORDER[hit["severity"]]:
            hit["severity"] = severity
        return
    reqs.append({"token": token, "severity": severity, "detail": detail})


def _track_requirements(track: dict, spec: dict) -> list:
    reqs: list = []
    if track["role"] == "vocal" and (track["vocal"] or {}).get("mode") == "hum":
        _add(reqs, "vocal.hum", SEV_AUDIBLE,
             "声乐轨没有歌词，只能按哼唱/元音发声")
    elif track["role"] == "vocal":
        for syl in track["vocal"]["syllables"]:
            _add(reqs, f"vocal.{syl['language']}", SEV_STRUCTURAL,
                 f"{track['id']} 需要 {syl['language']} 发音")
        for syl in track["vocal"]["syllables"]:
            if syl["segment_timing"]:
                _add(reqs, "vocal.segment_timing", SEV_STRUCTURAL,
                     "存在多段音节，段级起止时间必须被渲染器采用")
            if syl["has_initial"]:
                _add(reqs, "vocal.initial", SEV_AUDIBLE, "需要声母")
            if syl["has_coda"]:
                _add(reqs, "vocal.coda", SEV_AUDIBLE, "需要韵尾")
            if 1 <= syl["tone"] <= 5:
                _add(reqs, "vocal.tone", SEV_COSMETIC, "段级声调")
        if any(s.get("melisma") for s in track["vocal"]["syllables"]):
            _add(reqs, "vocal.melisma", SEV_COSMETIC, "一字多音（拖腔）")
    else:
        _add(reqs, f"instrument.{track['instrument']['type']}", SEV_STRUCTURAL,
             f"{track['id']} 是 {track['instrument']['type']}")
        prog = track["instrument"].get("program")
        if prog is not None:
            _add(reqs, f"gm.program.{prog}", SEV_STRUCTURAL, f"GM program {prog}")
        # 只有"无固定音高、无 GM program"的打击乐才需要鼓组映射；
        # 定音鼓（program 47）是按音高演奏的，不走 ch9。
        if track["instrument"].get("percussion") and prog is None:
            _add(reqs, "percussion.kit", SEV_STRUCTURAL, "鼓组需要 ch9 映射")

    for p in track["pedals"]:
        _add(reqs, f"pedal.{p['kind']}", SEV_AUDIBLE, f"{len(track['pedals'])} 段踏板")
    for c in track["curves"]:
        _add(reqs, f"curve.{c['param']}", _curve_severity(c["param"]), "控制曲线")
    for t in track["turns"]:
        _add(reqs, f"turn.{t['kind']}", SEV_AUDIBLE, "音头转折")
    for n in track["events"]:
        if n["excitation"] != "impulse":
            _add(reqs, f"excite.{n['excitation']}", SEV_COSMETIC, "非击弦激励")
    return reqs


# ══════════════════════════════════════════════════════════════════
# 4. 组装
# ══════════════════════════════════════════════════════════════════

def _timeline_end(doc, tracks: list) -> int:
    end = 0
    for t in tracks:
        for n in t["events"]:
            end = max(end, n["end_us"])
        for p in t["pedals"]:
            end = max(end, p["end_us"] or p["start_us"])
    return int(end + int(getattr(doc, "trailing_silence_us", 0) or 0))


def build(doc, source: str | None = None) -> dict:
    """MS 文档 → RenderPlan（dict，可直接 JSON 序列化）。"""
    instruments = list(getattr(doc, "instruments", []) or [])
    segs_by_event: dict = {}
    for s in (getattr(doc, "segments", []) or []):
        if getattr(s, "event_id", ""):
            segs_by_event.setdefault(s.event_id, []).append(s)

    # 乐器实例：文件里 P1..Pn ↔ instrument_id 1..n；空乐器表 = 隐式单钢琴
    if instruments:
        specs = [(i.id, i.type, i.subtype, i.section, i) for i in instruments]
    else:
        specs = [("P1", "acoustic_grand_piano", None, None, None)]

    # 先算一个粗略的收尾时刻，供开放式音符（release 为空）使用
    raw_end = 0
    for e in doc.events:
        raw_end = max(raw_end, _note_end(e))
    for p in (getattr(doc, "pedals", []) or []):
        raw_end = max(raw_end, p.end_us or p.start_us)
    open_end = int(raw_end + int(getattr(doc, "trailing_silence_us", 0) or 0))

    tracks = []
    build_issues: list = []
    used_event_ids: set = set()
    for idx, (iid, type_code, subtype, section, obj) in enumerate(specs, start=1):
        spec = _resolve_instrument(type_code, subtype)
        evs = [e for e in doc.events if int(e.instrument_id) == idx]
        if not evs and not any(
                getattr(s, "event_id", "") in used_event_ids for s in doc.segments):
            # 允许空轨（保留编制信息），不当作错误
            pass
        notes = [_event_row(e, open_end) for e in sorted(
            evs, key=lambda x: (x.onset_us, x.id))]
        notes.sort(key=lambda n: (n["onset_us"], n["id"]))
        used_event_ids |= {n["id"] for n in notes}
        id_by_event = {n["id"]: n for n in notes}

        pedals = [_pedal_row(p) for p in getattr(doc, "pedals", [])
                  if int(p.instrument_id) == idx]
        pedals.sort(key=lambda p: (p["start_us"], p["id"] or ""))
        curves = [_curve_row(c) for c in getattr(doc, "curves", [])
                  if int(c.instrument_id) == idx]
        curves.sort(key=lambda c: (c["time_us"], c["param"]))
        turns = []
        for t in getattr(doc, "turns", []) or []:
            if t.event_id in id_by_event:
                turns.append(_turn_row(t))
        turns.sort(key=lambda t: (id_by_event[t["event_id"]]["onset_us"], t["kind"]))

        family = spec.get("family")
        vocal_events = [n for n in notes if n["id"] in segs_by_event]
        role = "vocal" if (family == "voice" or vocal_events) else "instrument"

        vocal = None
        if role == "vocal":
            syllables = []
            for n in notes:
                rows = segs_by_event.get(n["id"])
                if rows:
                    syllables.append(_syllables(rows, n))
            if syllables:
                _normalize_vocal(syllables, build_issues, iid)
                langs = sorted({s["language"] for s in syllables})
                vocal = {"mode": "lyrics",
                         "language": langs[0] if len(langs) == 1 else langs,
                         "languages": langs,
                         "syllables": syllables}
            else:
                # 声乐乐器但没有任何歌词：只能哼唱（与 analyze/vocal_plan 的
                # build_hum_plan 同口径），不能假装它是一首有词歌。
                vocal = {"mode": "hum", "language": None, "languages": [],
                         "syllables": []}
                build_issues.append(_issue(
                    "warn", "vocal-hum-no-lyrics",
                    f"{iid} 是声乐轨但「## 人声段」没有它的歌词，按哼唱处理"))

        for n in notes:
            n.pop("_end_us", None)

        rng = [min((n["semitone"] for n in notes), default=None),
               max((n["semitone"] for n in notes), default=None)]
        track = {
            "id": iid,
            "instrument_id": idx,
            "role": role,
            "instrument": {
                "type": type_code,
                "subtype": subtype,
                "section": section,
                "family": family,
                "category": spec.get("category"),
                "program": spec.get("program"),
                "percussion": spec.get("category") == "percussion",
                "range": list(spec.get("range") or [0, 127]),
            },
            "events": notes,
            "pedals": pedals,
            "curves": curves,
            "turns": turns,
            "vocal": vocal,
            "stats": {
                "events": len(notes),
                "max_polyphony": max_polyphony([{**n, "_end_us": n["end_us"]}
                                                for n in notes]),
                "range": rng,
                "has_open_notes": any(n["open"] for n in notes),
            },
        }
        if obj is not None and getattr(obj, "constraints", None):
            track["instrument"]["constraints"] = dict(obj.constraints)
        track["requirements"] = _track_requirements(track, spec)
        tracks.append(track)

    timeline_end = _timeline_end(doc, tracks)

    # 全局需求：按 token 合并，记录涉及哪些轨
    global_reqs: dict = {}
    for t in tracks:
        for r in t["requirements"]:
            item = global_reqs.setdefault(r["token"], {
                "token": r["token"], "severity": r["severity"],
                "detail": r["detail"], "tracks": []})
            item["tracks"].append(t["id"])
            if SEVERITY_ORDER[r["severity"]] < SEVERITY_ORDER[item["severity"]]:
                item["severity"] = r["severity"]

    plan = {
        "version": PLAN_VERSION,
        "kind": "render-plan",
        "source": {"path": source, "ms": int(getattr(doc, "ms", 1) or 1)},
        "timeline": {
            "start_us": 0,
            "end_us": timeline_end,
            "duration_s": round(timeline_end / 1e6, 3),
            "trailing_silence_us": int(getattr(doc, "trailing_silence_us", 0) or 0),
        },
        "tracks": tracks,
        "requirements": sorted(global_reqs.values(),
                               key=lambda r: (SEVERITY_ORDER[r["severity"]], r["token"])),
        "stats": {
            "tracks": len(tracks),
            "events": sum(t["stats"]["events"] for t in tracks),
            "vocal_tracks": sum(1 for t in tracks if t["role"] == "vocal"),
            "syllables": sum(len(t["vocal"]["syllables"]) if t["vocal"] else 0
                             for t in tracks),
            "segments": sum(len(s["segments"]) for t in tracks if t["vocal"]
                            for s in t["vocal"]["syllables"]),
        },
    }
    plan["issues"] = build_issues + validate(plan)
    plan["digest"] = digest(plan)
    return plan


# ══════════════════════════════════════════════════════════════════
# 5. 自检：计划自身是否可信
# ══════════════════════════════════════════════════════════════════

def _issue(level: str, code: str, detail: str) -> dict:
    return {"level": level, "code": code, "detail": detail}


def validate(plan: dict) -> list:
    """检查计划内部一致性。**先信计划，再信渲染**——计划错了，后面全是假的。"""
    issues: list = []
    seen: dict = {}
    for t in plan.get("tracks", []):
        for n in t["events"]:
            if n["id"] in seen:
                issues.append(_issue("error", "duplicate-event",
                                     f"{n['id']} 同时出现在 {seen[n['id']]} 与 {t['id']}"))
            seen[n["id"]] = t["id"]
            if n["dur_us"] <= 0:
                issues.append(_issue("error", "non-positive-duration",
                                     f"{t['id']}/{n['id']} dur_us={n['dur_us']}"))
            if n["onset_us"] < 0:
                issues.append(_issue("error", "negative-onset",
                                     f"{t['id']}/{n['id']} onset_us={n['onset_us']}"))
        if t["role"] == "vocal":
            if not t["vocal"]:
                issues.append(_issue("error", "vocal-without-plan",
                                     f"{t['id']} 是声乐轨但计划里没有 vocal 结构"))
            elif t["vocal"].get("mode") == "lyrics" and not t["vocal"]["syllables"]:
                issues.append(_issue("error", "vocal-without-lyrics",
                                     f"{t['id']} 声明为有词歌，但没有可唱的音节"))
            for syl in (t["vocal"]["syllables"] if t["vocal"] else []):
                segs = syl["segments"]
                if not segs:
                    issues.append(_issue("error", "syllable-without-segment",
                                         f"{t['id']}/{syl['event_id']} 没有段"))
                    continue
                idx = [s["index"] for s in segs]
                if idx != list(range(len(segs))):
                    issues.append(_issue("error", "segment-index",
                                         f"{t['id']}/{syl['event_id']} index={idx}"))
                total = sum(s["dur_us"] for s in segs)
                if abs(total - syl["dur_us"]) > max(10, int(syl["dur_us"] * 0.02)):
                    issues.append(_issue(
                        "warn", "segment-duration-sum",
                        f"{t['id']}/{syl['event_id']} 段和 {total}µs ≠ 音符 {syl['dur_us']}µs"))
                cursor = syl["onset_us"]
                for s in segs:
                    if abs(s["onset_us"] - cursor) > 10:
                        issues.append(_issue(
                            "warn", "segment-gap",
                            f"{t['id']}/{syl['event_id']} 段 {s['index']} 起点 {s['onset_us']} "
                            f"≠ 预期 {cursor}"))
                    cursor = s["onset_us"] + s["dur_us"]
    return issues


# ══════════════════════════════════════════════════════════════════
# 6. 读写
# ══════════════════════════════════════════════════════════════════

def dumps(plan: dict, indent: int = 2) -> str:
    return json.dumps(plan, ensure_ascii=False, indent=indent)


def dump(plan: dict, path) -> None:
    from pathlib import Path
    Path(path).write_text(dumps(plan), encoding="utf-8")


def loads(text: str) -> dict:
    plan = json.loads(text)
    if plan.get("kind") != "render-plan":
        raise ValueError("不是 render-plan：" + str(plan.get("kind")))
    return plan


def load(path) -> dict:
    from pathlib import Path
    return loads(Path(path).read_text(encoding="utf-8"))


__all__ = [
    "PLAN_VERSION", "SEV_STRUCTURAL", "SEV_AUDIBLE", "SEV_COSMETIC",
    "SEVERITY_ORDER", "build", "validate", "digest", "pitch_name", "velocity_of",
    "max_polyphony", "dumps", "dump", "loads", "load",
]
