# -*- coding: utf-8 -*-
"""人声前端：MS 发音段 → 逐音素时间表（与合成算法无关）。

**这一层是「我们的格式」和「任何声码器」之间唯一必须存在的翻译**。
它只做四件事，一件也不多：

  ① **段级绝对时间**：读段自带的 `onset_us` / `release_us`，不按比例重新摊。
     段与段之间的空档（声母早收、韵尾晚起）原样保留——这是现有引擎全丢掉的信息。
  ② **段级声调 → 一条连续 F0 轮廓**：整音一条线，段只是在这条线上分段。
     全段同调 = 轮廓只走一次（旧实现每段各走一遍，三声做三次 214）。
     某段换了调 = 该段用局部轮廓（格式允许的变调写法）。
  ③ **旧数据降级**：段的文本是汉字、没有音素时，用 pypinyin 拆出
     声母/介音/韵腹/韵尾，**只在这一个段的时长内**分配，并记一条 `legacy-char` 警告。
     这是兼容路径，不是格式本身。
  ④ **音色查表**：音素 → 方式/部位/共振峰。查不到就留空，由后端给缺省。

合成（源-滤波、拼接、神经声码）都在后端，换后端不用改这一层。
"""
from __future__ import annotations

from dataclasses import dataclass, field

import pinyin as py

# 韵尾的共振峰目标（i/u 是滑音终点，n/ng 是鼻音）
CODA_FORMANTS = {
    "i": (300, 2300, 3000),
    "u": (320, 800, 2300),
    "o": (500, 900, 2400),
    "n": (250, 1500, 2500),
    "ng": (250, 2000, 2600),
}

# 声母部位 → 鼻音/近音的共振峰
NASAL_FORMANTS = {
    "bilabial": (250, 1000, 2200),
    "alveolar": (250, 1500, 2500),
    "retroflex": (260, 1600, 2400),
    "palatal": (260, 1800, 2500),
    "velar": (250, 2000, 2600),
    "labiodental": (250, 1100, 2300),
}

DEFAULT_FORMANTS = (500, 1500, 2500)

# 段类型 → 默认权重（只用于旧数据在同一段内再切分）
_SPLIT_WEIGHT = {"initial": 0.18, "medial": 0.08, "nucleus": 0.60, "coda": 0.14}


@dataclass
class Phone:
    """一个发音段。**时间是绝对的**（相对全曲），不是比例。"""
    phone: str
    kind: str
    start_us: int
    end_us: int
    tone: int = 0               # 0 = 继承整音
    turn: int = 0
    voiced: bool = True
    manner: str = ""            # plosive / fricative / affricate / nasal / lateral / approximant
    place: str = ""
    aspirated: bool = False
    formants: tuple = ()
    src: str = "segment"        # segment | legacy-expanded | default

    @property
    def dur_us(self) -> int:
        return max(0, self.end_us - self.start_us)


@dataclass
class Note:
    event_id: str
    onset_us: int
    end_us: int
    semitone: float
    tone: int
    turn: int
    char: str
    phones: list = field(default_factory=list)
    breathiness: float = 0.25
    melisma: bool = False       # 与前一音同 binding：拖腔，不再走声调轮廓
    group: str | None = None    # binding
    dynamics: int = 1000        # 事件的力度（‰，1000 = 中性）；后端用来做句内起伏

    @property
    def dur_us(self) -> int:
        return max(0, self.end_us - self.onset_us)


@dataclass
class Schedule:
    notes: list = field(default_factory=list)
    issues: list = field(default_factory=list)
    total_us: int = 0

    def count(self, kind: str) -> int:
        return sum(1 for n in self.notes for p in n.phones if p.kind == kind)

    def phones(self) -> int:
        return sum(len(n.phones) for n in self.notes)


def _is_hanzi(s: str) -> bool:
    return bool(s) and all("\u4e00" <= ch <= "\u9fff" for ch in s)


def _resolve_phone(kind: str, text: str) -> dict:
    """段文本 → 发音参数。文本可能是音素，也可能是汉字（旧数据）。"""
    if kind == "initial":
        feat = py.INITIAL_FEATURES.get(text)
        if feat:
            manner, place, voiced, asp = feat
            fmt = NASAL_FORMANTS.get(place, DEFAULT_FORMANTS) if manner in (
                "nasal", "lateral", "approximant") else ()
            return {"manner": manner, "place": place, "voiced": bool(voiced),
                    "aspirated": bool(asp), "formants": fmt, "src": "segment"}
        return {"src": "default", "voiced": False}
    if kind in ("medial", "nucleus", "coda"):
        fmt = py.VOWEL_FORMANTS.get(text) or CODA_FORMANTS.get(text)
        if fmt:
            return {"formants": tuple(fmt), "voiced": True, "src": "segment"}
        return {"src": "default", "voiced": True}
    return {"src": "default"}


def _legacy_split(text: str, start_us: int, end_us: int, tone: int) -> tuple:
    """汉字 → 音素段。只在给定的这一段时长内分配。

    返回 `(phones, pinyin, tone_from_pinyin)`；查不到拼音就返回空。
    """
    try:
        from pypinyin import lazy_pinyin, Style
    except Exception:
        return [], "", tone
    try:
        raw = lazy_pinyin(text, style=Style.TONE3, errors="ignore")
    except Exception:
        return [], "", tone
    if not raw or not raw[0]:
        return [], "", tone
    syl = raw[0]
    t_from = 0
    if syl and syl[-1].isdigit():
        t_from = int(syl[-1])
        syl = syl[:-1]
    norm = py.normalize(syl)
    ini, fin = py.split_initial(norm)
    medial, nucleus, coda = py.FINALS.get(fin, ("", fin, ""))
    units = []
    if ini:
        units.append(("initial", ini))
    if medial:
        units.append(("medial", medial))
    if nucleus:
        units.append(("nucleus", nucleus))
    if coda:
        units.append(("coda", coda))
    if not units:
        return [], syl, tone

    span = max(1, end_us - start_us)
    weight = {k: _SPLIT_WEIGHT.get(k, 0.1) for k, _ in units}
    if span >= 600_000:                      # 长音把多出来的时间给韵腹
        extra = 0.25 * (len(units) - 1)
        for k in weight:
            weight[k] *= (1 - extra) if k != "nucleus" else (1 + extra)
    total = sum(weight.values()) or 1.0
    phones, pos = [], start_us
    for i, (kind, ph) in enumerate(units):
        d = int(round(span * weight[kind] / total))
        if i == len(units) - 1:
            d = max(1, end_us - pos)
        info = _resolve_phone(kind, ph)
        phones.append(Phone(phone=ph, kind=kind, start_us=pos, end_us=pos + d,
                            tone=0, voiced=info.get("voiced", True),
                            manner=info.get("manner", ""), place=info.get("place", ""),
                            aspirated=info.get("aspirated", False),
                            formants=info.get("formants", ()),
                            src="legacy-expanded"))
        pos += d
    return phones, syl, (tone or t_from)


def build_schedule(doc, instrument_id: int | None = None,
                   *, legacy_pinyin: bool = True) -> Schedule:
    """曲谱 → 逐音素时间表。

    只处理「有段」的声部；段挂在事件上，事件决定音高与音长。
    `instrument_id` 给了就只取该声部。
    """
    sch = Schedule()
    events = {}
    for e in getattr(doc, "events", []) or []:
        if instrument_id is not None and int(getattr(e, "instrument_id", 0)) != int(instrument_id):
            continue
        events[e.id] = e

    by_ev: dict = {}
    for s in getattr(doc, "segments", []) or []:
        if not getattr(s, "event_id", ""):
            continue
        if s.event_id not in events:
            continue
        by_ev.setdefault(s.event_id, []).append(s)
    for k in by_ev:
        by_ev[k].sort(key=lambda x: (int(x.index), x.kind))

    order = sorted(by_ev, key=lambda i: (events[i].onset_us, i))
    prev_bind, prev_end = None, None
    legacy_warned = 0
    tone_missing = 0
    for eid in order:
        e = events[eid]
        rows = by_ev[eid]
        bind = rows[0].binding_id or rows[0].structure_id
        melisma = prev_bind is not None and bind == prev_bind
        tone = next((int(r.tone) for r in rows if int(getattr(r, "tone", 0) or 0)), 0)

        phones = []
        for r in rows:
            st = int(getattr(r, "onset_us", 0) or 0)
            en = int(getattr(r, "release_us", 0) or 0)
            if en <= st:                     # 旧数据没有段内时间 → 按本音补齐
                st = int(e.onset_us) if not phones else phones[-1].end_us
                en = st + 1
            text = str(r.text or "")
            if legacy_pinyin and _is_hanzi(text):
                sub, _py, t_from = _legacy_split(text, st, en, tone)
                if sub:
                    phones += sub
                    tone = tone or t_from
                    legacy_warned += 1
                    continue
            info = _resolve_phone(r.kind, text)
            phones.append(Phone(phone=text, kind=r.kind, start_us=st, end_us=en,
                                tone=int(getattr(r, "tone", 0) or 0),
                                turn=int(getattr(r, "turn", 0) or 0),
                                voiced=info.get("voiced", True),
                                manner=info.get("manner", ""),
                                place=info.get("place", ""),
                                aspirated=info.get("aspirated", False),
                                formants=info.get("formants", ()),
                                src=info.get("src", "segment")))

        # 旧数据可能整段不带时间（`VoiceSegment` 只有 kind/text/tone）。
        # 这种情况按段类型权重把整音切开——不能留成 1µs 的空段，否则整音静音。
        if phones and any(p.end_us <= p.start_us + 1 for p in phones):
            note_end = int(e.release_us if e.release_us is not None else e.onset_us)
            if note_end <= int(e.onset_us):
                note_end = int(e.onset_us) + 1
            span = note_end - int(e.onset_us)
            weights = [_SPLIT_WEIGHT.get(p.kind, 0.1) for p in phones]
            tot = sum(weights) or 1.0
            pos = int(e.onset_us)
            for i, p in enumerate(phones):
                d = span - (pos - int(e.onset_us)) if i == len(phones) - 1 \
                    else int(round(span * weights[i] / tot))
                p.start_us, p.end_us = pos, pos + max(1, d)
                pos = p.end_us

        if not phones:
            continue
        if tone == 0:
            tone_missing += 1
            tone = 5
        end_us = int(e.release_us if e.release_us is not None else e.onset_us)
        # 段可能超出事件（韵尾留到下一音之前），以段的实际范围为准
        end_us = max(end_us, phones[-1].end_us)
        dyn = getattr(e, "dynamics", None)
        dyn_pm = (int(dyn.permille) if getattr(dyn, "state", "") == "VALUE"
                  and getattr(dyn, "permille", None) else 1000)
        sch.notes.append(Note(
            event_id=eid, onset_us=int(e.onset_us), end_us=end_us,
            semitone=float(e.pitch.semitone), tone=tone,
            turn=int(getattr(rows[0], "turn", 0) or 0), char="".join(str(r.text or "") for r in rows),
            phones=phones,
            breathiness=0.25 if tone == 5 else 0.3,
            melisma=melisma, group=bind, dynamics=dyn_pm))
        prev_bind, prev_end = bind, end_us

    if tone_missing:
        sch.issues.append({"code": "V-tone-missing", "severity": "warn",
                           "detail": f"{tone_missing} 个音没有声调（多为叹词/语气词），按平调处理"})
    if legacy_warned:
        sch.issues.append({"code": "legacy-char-expanded", "severity": "warn",
                           "detail": f"{legacy_warned} 个段的文本是汉字，已按拼音拆成音素"
                                     f"（兼容路径；正式写法应直接把段写成音素）"})
    sch.total_us = max((n.end_us for n in sch.notes), default=0)
    return sch


def tone_curve(tone: int, n: int) -> "object":
    """声调 → 归一化音高轮廓（0..1），长度 n。"""
    import numpy as np
    pts = py.TONE_CONTOURS.get(int(tone) or 0, py.TONE_CONTOURS[0])
    xs = np.array([p[0] for p in pts], dtype=float)
    ys = np.array([p[1] for p in pts], dtype=float)
    return np.interp(np.linspace(0.0, 1.0, max(1, n)), xs, ys)


def semitone_track(note: Note, n: int, *, tone_semis: float = 1.2,
                   vibrato_hz: float = 5.4, vibrato_semis: float = 0.0,
                   vib_delay_s: float = 0.18, sr: int = 44100) -> "object":
    """整音一条半音轮廓：旋律音高 + 声调 + 颤音。

    **声调在整音上走一次**，段只决定各自的时值——这是与旧实现最大的差别。
    拖腔音不再走声调（声调属于音节起音）。
    """
    import numpy as np
    base = np.full(n, float(note.semitone))
    if not note.melisma and n > 4:
        tones = {p.tone for p in note.phones if p.tone}
        if len(tones) <= 1:
            # 全段同调（或不带段级调）：轮廓在整音上走一次
            base = base + (tone_curve(note.tone, n) - 0.6) * tone_semis
        else:
            # 段级变调：每段的调只在自己那一段上生效，接缝做 40ms 平滑
            for p in note.phones:
                a = int(round((p.start_us - note.onset_us) / 1e6 * sr))
                b = int(round((p.end_us - note.onset_us) / 1e6 * sr))
                a, b = max(0, min(a, n)), max(0, min(b, n))
                if b - a < 3:
                    continue
                base[a:b] = note.semitone + (tone_curve(p.tone or note.tone, b - a) - 0.6) * tone_semis
            sm = max(2, int(0.04 * sr))
            if sm < n:
                k = np.ones(sm) / sm
                # 必须边缘延拓再 valid 卷积：`mode="same"` 会在两端少算样本数，
                # 把首尾音高直接砍半（实测 60 半音变成了 30.2）。
                pad = sm // 2
                ext = np.pad(base, pad, mode="edge")
                base = np.convolve(ext, k, mode="valid")[:n]
    if vibrato_semis > 0 and n > int(vib_delay_s * sr):
        t = np.arange(n) / sr
        ramp = np.clip((t - vib_delay_s) / max(1e-6, vib_delay_s), 0.0, 1.0)
        base = base + vibrato_semis * ramp * np.sin(2 * np.pi * vibrato_hz * t)
    return base


def formant_track(note: Note, n: int, sr: int = 44100) -> "object":
    """逐样本 F1/F2/F3（带段间协同发音插值，不是硬切）。"""
    import numpy as np
    nf = 3
    out = np.zeros((n, nf), dtype=np.float64)
    if not note.phones:
        return np.tile(np.array(DEFAULT_FORMANTS, dtype=float), (n, 1))

    # 段的目标值：缺共振峰的段沿用最近的已知值
    targets: list = []
    last = None
    for p in note.phones:
        f = tuple(p.formants) if p.formants else (last or DEFAULT_FORMANTS)
        targets.append(f)
        last = f
    starts = [max(0, int(round((p.start_us - note.onset_us) / 1e6 * sr))) for p in note.phones]
    ends = [min(n, int(round((p.end_us - note.onset_us) / 1e6 * sr))) for p in note.phones]
    for i, (p, f) in enumerate(zip(note.phones, targets)):
        a, b = starts[i], ends[i]
        if b <= a:
            continue
        out[a:b] = f
        # 与后一段之间做过渡（协同发音）：后段起点前 35% 内插值
        if i + 1 < len(note.phones):
            nb = starts[i + 1]
            if nb > b:                       # 段间有缝隙：保持
                out[b:nb] = f
            else:
                trans = min(int(0.035 * sr), (ends[i] - a) // 2)
                if trans > 1:
                    x0 = max(a, b - trans)
                    w = np.linspace(0.0, 1.0, b - x0)[:, None]
                    out[x0:b] = np.array(f) * (1 - w) + np.array(targets[i + 1]) * w
    # 头尾补齐
    first = next((i for i in range(n) if out[i].any()), n)
    if first > 0:
        out[:first] = out[first] if first < n else DEFAULT_FORMANTS
    lastv = out[n - 1]
    for i in range(n - 1, -1, -1):
        if out[i].any():
            lastv = out[i]
            break
    for i in range(n - 1, -1, -1):
        if not out[i].any():
            out[i] = lastv
    return out


def build_hum_schedule(doc, *, phone: str = "m", instrument_id: int | None = None) -> Schedule:
    """无词声乐（voice_hum）：每个音一个鼻音/元音段，音高来自谱面。"""
    sch = Schedule()
    hum_ids = {i.id for i in getattr(doc, "instruments", []) or []
               if getattr(i, "type", None) in ("voice_hum", "vocal_fold")}
    fmt = py.VOWEL_FORMANTS.get(phone, (250, 1000, 2200))
    for e in getattr(doc, "events", []) or []:
        if instrument_id is not None and int(getattr(e, "instrument_id", 0)) != int(instrument_id):
            continue
        if hum_ids and f"P{int(getattr(e, 'instrument_id', 0))}" not in hum_ids:
            continue
        end = int(e.release_us if e.release_us is not None else e.onset_us)
        if end <= e.onset_us:
            continue
        sch.notes.append(Note(
            event_id=e.id, onset_us=int(e.onset_us), end_us=end,
            semitone=float(e.pitch.semitone), tone=5, turn=0, char="哼",
            phones=[Phone(phone=phone, kind="nucleus", start_us=int(e.onset_us),
                          end_us=end, formants=fmt, src="hum")],
            breathiness=0.3))
    sch.total_us = max((n.end_us for n in sch.notes), default=0)
    return sch
