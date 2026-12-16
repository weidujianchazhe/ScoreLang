# -*- coding: utf-8 -*-
"""ACV 音素体系 ↔ MS 发音段：双向映射。

**为什么需要这一层**：ACV-001（ArchiVoice 公开男声，CC BY-SA 4.0）的中文音素体系把
**韵尾拆成独立音素**（`chang` = `ch A ng`，`fan` = `f a N`），韵腹还按韵尾做同位异音
（`bang` 用 `A`、`qiang` 用 `iA`、`dun` 用 `V`）。这与我们
「initial / medial / nucleus / coda」的段模型是同一个粒度。

**对照表不是猜的**：全部按官方字典 `dict-cn-CLI.txt`（2026-01 版）逐条对齐，
`tests/acv_phonemes_test.py` 里有一份字典节选做逐行校验。三条对齐规则：

  ① **声母一对一**（`ch`→`ch`、`zh`→`zh`、`r`→`r`），零声母另走 `y/w/rr` 一套。
  ② **介音 + 韵腹合成一个音素**：ACV 有 `ia / ie / iA / iO / ua / uE / uo / V / yE / yI`
     这类「介音+韵腹」的合成音素，MS 里 medial 与 nucleus 的边界在 ACV 不存在。
     合并后取其**并集时长**。
  ③ **韵尾独立**：`n`→`N`、`ng`→`ng`，时长取 MS 的 coda 段。这一条是关键——
     DiffSinger 官方中文表没有这两个单音，ACV 有。

保真度：**声母边界 ✅ / 韵尾边界 ✅ / 介音-韵腹边界 ❌（合并）**。
"""
from __future__ import annotations

from dataclasses import dataclass

# 韵母 → ACV 音素序列（有初始声母时用；逐条对齐官方字典）
FINALS_TO_ACV = {
    "a": ("a",), "o": ("O",), "e": ("e",), "i": ("i",), "u": ("u",),
    "v": ("yu",), "ü": ("yu",), "er": ("er",),
    "m": ("m",), "n": ("n",), "ng": ("ng",),
    "ai": ("a", "ii"), "ei": ("E", "ii"), "ao": ("A", "U"), "ou": ("O", "U"),
    "an": ("a", "N"), "en": ("e", "N"), "ang": ("A", "ng"), "eng": ("e", "ng"),
    "ong": ("O", "ng"),
    "ia": ("ia",), "ie": ("ie",), "iao": ("iA", "U"), "iou": ("iO", "U"),
    "iu": ("iO", "U"), "ian": ("ie", "N"), "in": ("I", "N"), "iang": ("iA", "ng"),
    "ing": ("I", "ng"), "iong": ("iO", "ng"),
    "ua": ("ua",), "uo": ("uo",), "uai": ("ua", "ii"), "uei": ("uE", "ii"),
    "ui": ("uE", "ii"), "uan": ("ua", "N"), "uen": ("V", "N"), "un": ("V", "N"),
    "uang": ("uA", "ng"), "ueng": ("u", "e", "ng"),
    "ve": ("yE",), "üe": ("yE",), "van": ("yE", "N"), "üan": ("yE", "N"),
    "vn": ("yI", "N"), "ün": ("yI", "N"),
}

# 零声母（拼音写作 y/w/yu 系）：ACV 用 y / w / rr 当声母音素
ZERO_INITIAL = {
    "a": ("a",), "o": ("O",), "e": ("e",), "er": ("er",),
    "ai": ("a", "ii"), "ei": ("E", "ii"), "ao": ("A", "U"), "ou": ("O", "U"),
    "an": ("a", "N"), "en": ("e", "N"), "ang": ("A", "ng"), "eng": ("e", "ng"),
    "ong": ("O", "ng"),
    "i": ("i",), "ia": ("y", "a"), "ie": ("y", "E"), "iao": ("y", "A", "U"),
    "iou": ("y", "O", "U"), "iu": ("y", "O", "U"), "ian": ("y", "E", "N"),
    "in": ("I", "N"), "iang": ("y", "A", "ng"), "ing": ("I", "ng"),
    "iong": ("y", "O", "ng"),
    "u": ("u",), "ua": ("w", "a"), "uo": ("w", "O"), "uai": ("w", "a", "ii"),
    "uei": ("w", "E", "ii"), "ui": ("w", "E", "ii"), "uan": ("w", "a", "N"),
    "uen": ("w", "e", "N"), "un": ("w", "e", "N"), "uang": ("w", "A", "ng"),
    "ueng": ("w", "e", "ng"),
    "v": ("yu",), "ü": ("yu",), "ve": ("rr", "E"), "üe": ("rr", "E"),
    "van": ("rr", "E", "N"), "üan": ("rr", "E", "N"), "vn": ("yI", "N"),
    "ün": ("yI", "N"),
}

# 唇音 + o 读 uo（玻/波/摸），f + o 读 O（佛）。字典里就这两类。
O_AS_UO_INITIALS = ("b", "p", "m")

INITIAL_TO_ACV = {k: k for k in
                  ("b", "p", "m", "f", "d", "t", "n", "l", "g", "k", "h",
                   "j", "q", "x", "zh", "ch", "sh", "r", "z", "c", "s")}

# 没有独立韵尾段时的内部切分比例。**不能均分**：复韵母的尾滑音（ii/U）
# 在真语音里只占后 1/3 左右，均分会让 `ai` 听起来像 `a-i` 两个音节。
_SPLIT_RATIO = {2: (0.68, 0.32), 3: (0.25, 0.40, 0.35)}

# 拼音正字 → 我们拆出来的韵腹写法不一致的几处。
# `pinyin.FINALS` 给的是**音值**（ing = i+e+ng [iəŋ]、ian = i+e+n [iɛn]），
# 用它反推正字会得到 `ieng`/`ien` 这种不存在的韵母，查表就落空。
_FINAL_ALIAS = {"ieng": "ing", "ien": "ian", "ven": "van", "vean": "van",
                "veng": "veng", "io": "ia"}


@dataclass
class AcvUnit:
    phone: str
    start_us: int
    end_us: int
    from_kinds: tuple = ()          # 覆盖了哪些 MS 段类型

    @property
    def dur_us(self) -> int:
        return max(0, self.end_us - self.start_us)


def final_of(medial: str, nucleus: str, coda: str) -> str:
    """(介音, 韵腹, 韵尾) → 韵母拼写。"""
    if not medial and not coda:
        return nucleus or "a"
    cand = f"{medial}{nucleus}{coda}"
    cand = _FINAL_ALIAS.get(cand, cand)
    for short, full in (("iu", "iou"), ("ui", "uei"), ("un", "uen")):
        if cand.endswith(short) and full in FINALS_TO_ACV:
            return full
    return cand


def phones_for(final: str, initial: str = "") -> tuple:
    """一个音节 → ACV 音素序列（不含时序）。"""
    # i 的三个同位异音：zhi/chi/shi/ri 用 ih，zi/ci/si 用 i0，其余用 i
    if final == "i":
        if initial in ("zh", "ch", "sh", "r"):
            return ("ih",)
        if initial in ("z", "c", "s"):
            return ("i0",)
    o_rule = ("uo",) if (final == "o" and initial in O_AS_UO_INITIALS) else None
    if not initial:
        seq = ZERO_INITIAL.get(final)
        if seq:
            return seq
    if o_rule:
        return o_rule
    seq = FINALS_TO_ACV.get(final)
    if seq:
        return seq
    # 查不到就退回朴素拆法，不让整首曲子挂掉
    return (final,)


def _txt(p) -> str:
    """段文本。`sing_score.Phone` 用 `phone`；早期版本 / 外部对象用过 `text`。"""
    return getattr(p, "phone", None) or getattr(p, "text", "") or ""


def ms_to_acv(phones, *, initial: str = "", final: str = "") -> list:
    """MS 段序列 → ACV 音素序列（带时间）。

    `phones` 是 `sing_score.Phone` 列表（或任何带 kind/phone/start_us/end_us 的对象）。
    """
    if not phones:
        return []
    ini = initial or ""
    fin = final or ""
    if not fin:
        medial = next((_txt(p) for p in phones if p.kind == "medial"), "")
        nucleus = next((_txt(p) for p in phones if p.kind == "nucleus"), "a")
        coda = next((_txt(p) for p in phones if p.kind == "coda"), "")
        fin = final_of(medial, nucleus, coda)
    ini_phone = next((p for p in phones if p.kind == "initial"), None)
    ini_txt = _txt(ini_phone)
    if not ini:
        ini = ini_txt

    seq = phones_for(fin, ini)
    out: list = []
    if ini_txt:
        out.append(AcvUnit(INITIAL_TO_ACV.get(ini_txt, ini_txt),
                           ini_phone.start_us, ini_phone.end_us, ("initial",)))

    rest = [p for p in phones if p.kind != "initial"]
    if not rest:
        return out
    lead = [p for p in rest if p.kind in ("medial", "nucleus")]
    tail = [p for p in rest if p.kind == "coda"]
    lead_span = (lead[0].start_us, lead[-1].end_us) if lead else (rest[0].start_us, rest[0].end_us)
    tail_span = (tail[0].start_us, tail[-1].end_us) if tail else None

    # 韵母音素：最后一个如果是韵尾类音素（N/ng/ii/U）且我们确实有 coda 段，
    # 就把它钉在 coda 的真实时间上——这是整个映射最要紧的一条。
    tail_phone = seq[-1] if len(seq) > 1 and seq[-1] in ("N", "ng", "ii", "U") else None
    if tail_span and tail_phone:
        out.append(AcvUnit(seq[0], lead_span[0], lead_span[1],
                           tuple(p.kind for p in lead)))
        for ph in seq[1:-1]:
            out.append(AcvUnit(ph, lead_span[0], lead_span[1], ()))
        out.append(AcvUnit(seq[-1], tail_span[0], tail_span[1],
                           tuple(p.kind for p in tail)))
        return out

    if len(seq) == 1:
        out.append(AcvUnit(seq[0], lead_span[0], (tail_span or lead_span)[1],
                           tuple(p.kind for p in lead + tail)))
        return out

    # 其余（ai/ao/iu…）没有独立韵尾段：在韵母跨度内按语音学比例分
    a, b = lead_span
    if tail_span:
        b = tail_span[1]
    span = max(1, b - a)
    n = len(seq)
    ratios = _SPLIT_RATIO.get(n) or tuple(1.0 / n for _ in range(n))
    acc = 0.0
    for j, ph in enumerate(seq):
        acc_prev, acc = acc, acc + ratios[j]
        s = a + int(span * acc_prev)
        e = b if j == n - 1 else a + int(span * acc)
        out.append(AcvUnit(ph, s, e, tuple(p.kind for p in lead) if j == 0 else ()))
    return out


def coverage_report() -> dict:
    """对照表自检：我们的韵母表是否都被覆盖。"""
    import pinyin as py
    missing = [f for f in py.FINALS if f not in FINALS_TO_ACV]
    extra = [f for f in FINALS_TO_ACV if f not in py.FINALS]
    return {"missing": missing, "extra": extra,
            "finals": len(py.FINALS), "mapped": len(FINALS_TO_ACV)}
