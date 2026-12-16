# -*- coding: utf-8 -*-
"""DiffSinger（OpenUtau 官方口径）中文歌声渲染 —— 曲谱 → 人声 WAV。

**工程外工具**：与 midi_to_wav.py 同级。引擎只出曲谱，人声在这里出声。

用法
----
    python tools/ds_render.py song.md -o song_vocal.wav
    python tools/ds_render.py song.md -o v.wav --lyrics lyrics.txt --guide-midi guide.mid

歌词来源（优先级从高到低）
  1. 曲谱里的「## 人声段」小节（每个段带 text 与 event=音符 id）
  2. --lyrics 指定的文本文件：一行一个音节（汉字或拼音），空行 = 休止

声库 / 声码器
  默认 F:\\output\\tools\\vocal\\voicebanks\\Qixuan（DiffSinger 中文声库「绮萱」v2.7.0）
  声码器 deps\\nsf_hifigan\\nsf_hifigan.onnx
  可用 --voicebank / --vocoder 覆盖。

════════════════════════════════════════════════════════════════════════════════
**算法出处（本文件是 OpenUtau DiffSinger 渲染链的 Python 复刻，不是自创配方）**
  OpenUtau.Core/DiffSinger/DiffSingerBasePhonemizer.cs   分组 + 时长模型 + 对齐
  OpenUtau.Core/DiffSinger/DiffSingerRenderer.cs           acoustic 模型的喂法
  OpenUtau.Core/DiffSinger/DiffSingerVariance.cs           气声/浊音
  OpenUtau.Core/DiffSinger/DiffSingerUtils.cs              帧换算 / 补静音 / 词划分
════════════════════════════════════════════════════════════════════════════════

**最容易写错的三件事（本文件已按官方口径固定，改动前先读）**

① **音素归属**：一个音节 = 声母 + 韵母。官方把**声母挂在「前一个音符」的时段末尾**，
   韵母才占满自己那个音符。写成「声母在音符开头」会让韵母迟到一大截，起音听起来是空的。
   （旧版渲染器就是这么错的。）

② **时长由 dsdur 模型给**：声库 dsdur/ 里的时长模型预测**每个音素多少帧**（绝对帧数，
   会随音高/上下文变），再把每个「词组」按比例拉伸到音符栅格上。
   dsdur/dsconfig.yaml 的 predict_dur=true、variance 由 dsvariance/ 提供，两套模型分工不同。

③ **单位**：
  · pitch 模型 / variance 模型 的 `pitch` 输入输出 = **MIDI 半音**（69 = A4 = 440Hz），
    超出目标音 ±12 半音会被截断。
    ⚠ 早前版本误把 Hz 喂进去，等于每个音都被顶到高八度；再把 MIDI 数当 Hz 送进声码器，
      激励源变成 69Hz 蜂鸣 —— 那就是「一堆噪音」的来源。
  · acoustic 模型 与 声码器 的 `f0` 输入 = **Hz**。
  · acoustic 的 `velocity` = 2^((VELC-100)/100)，**默认 1.0**（速度倍率，不是力度）。
    ⚠ 早前版本把音符力度 0~1 直接当 velocity，等于让模型以 0.1~1 倍速演唱。
  · variance 模型的输出（气声/浊音）**不做 sigmoid**，直接夹到 [-96, 0]；
    且 `retake` 必须全 True（表示这些帧都要重算）。
    ⚠ 早前版本既做了 sigmoid 又把 retake 全设 False，结果气声/浊音全废。
  · acoustic 的 `durations` 是**逐音素帧数**，长度 = 音素序列长度，求和 = 总帧数。
  · head/tail 各补 8 帧 SP，音素之间的空隙也补 SP（与 OpenUtau 的 PaddedSegments 一致）。
  · 帧长 = hop 512 @ 44.1kHz = 11.6099 ms。
"""
from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

# 把 score-model 放进 sys.path（不写死绝对路径，工程整体搬走仍然有效）
_ROOT = Path(__file__).resolve().parent.parent / "score-model"
if _ROOT.is_dir() and str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

SR = 44100
HOP = 512
FRAME_MS = 1000.0 * HOP / SR          # 11.6099 ms/帧
HEAD_FRAMES = TAIL_FRAMES = 8
ZH_LANG = 3
PADDING_MS = 500.0                     # OpenUtau：句首留给声母的预排时间

DEFAULT_VOICEBANK = Path(os.environ.get("SCORE_VOICEBANK",
                                        r"F:\output\tools\vocal\voicebanks\Qixuan"))
DEFAULT_VOCODER = Path(os.environ.get("SCORE_VOCODER",
                                       r"F:\output\tools\vocal\deps\nsf_hifigan\nsf_hifigan.onnx"))


# ══════════════════════════════════════════════════════════════════
# 1. 词典（OpenUtau G2pDictionary：音素类型表 + 拼音→音素表）
# ══════════════════════════════════════════════════════════════════
class DsDict:
    """声库自带的 dsdict-zh.yaml。

    · symbols: 音素 → 类型（vowel / fricative / liquid / semivowel）
      OpenUtau 的 IsVowel = type=="vowel"；IsGlide = type in (semivowel, liquid)。
      中文库里没有 semivowel，liquid 只有 en/* 的五个，所以中文的 IsGlide 恒为 False。
    · entries: 拼音 → 音素列表，例如 "ta" -> ["zh/t", "zh/a"]。
      官方词典把 y/w 当介音单独成音素：yi -> zh/y + zh/i，yu -> zh/y0 + zh/v。
    """

    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else None
        self.symbols: dict[str, str] = {}
        self.entries: dict[str, list[str]] = {}

    def is_vowel(self, sym: str) -> bool:
        return self.symbols.get(sym) == "vowel"

    def query(self, grapheme: str) -> list[str] | None:
        return self.entries.get(grapheme)

    # ── 载入 ────────────────────────────────────────────────────
    @classmethod
    def load(cls, path: str | Path, cache_dir: Path | None = None) -> "DsDict":
        path = Path(path)
        cache = _cache_path(path, cache_dir)
        d = cls(path)
        if cache.is_file():
            try:
                blob = json.loads(cache.read_text(encoding="utf-8"))
                d.symbols = blob.get("symbols", {})
                d.entries = blob.get("entries", {})
                if d.symbols:
                    return d
            except Exception:
                pass
        d.symbols, d.entries = _parse_dsdict(path)
        try:
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps({"symbols": d.symbols, "entries": d.entries},
                                        ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass                                   # 缓存失败不影响使用
        return d


def _cache_path(src: Path, cache_dir: Path | None) -> Path:
    base = cache_dir or (Path(os.environ.get("LOCALAPPDATA") or Path.home())
                         / "ScoreLangCache")
    return base / f"{src.stem}.json"


def _parse_dsdict(path: Path) -> tuple[dict[str, str], dict[str, list[str]]]:
    """扫 dsdict-*.yaml，只取 zh/ 音素与纯中文拼音条目。

    文件有 13MB / 110 万行，用 PyYAML 解析要几十秒，这里走行扫描。
    """
    symbols: dict[str, str] = {}
    entries: dict[str, list[str]] = {}
    cur_sym: str | None = None
    cur_ent: str | None = None
    in_entries = False
    pinyin_re = re.compile(r"^[a-z]+$")
    with open(path, encoding="utf-8") as f:
        for line in f:
            s = line.rstrip("\n")
            if s.startswith("- symbol: "):
                cur_sym = s[len("- symbol: "):].strip()
                symbols[cur_sym] = ""
                cur_ent = None
                continue
            if s.startswith("- grapheme: "):
                cur_ent = s[len("- grapheme: "):].strip()
                entries[cur_ent] = []
                cur_sym = None
                continue
            if s.startswith("entries:"):
                in_entries = True
                cur_sym = cur_ent = None
                continue
            st = s.strip()
            if not st:
                continue
            if st.startswith("type: ") and cur_sym is not None:
                symbols[cur_sym] = st[len("type: "):].strip()
                continue
            if in_entries and cur_ent is not None and st.startswith("- "):
                entries[cur_ent].append(st[2:].strip())
                continue
            if st.startswith("- "):
                # symbols 段里的其它字段，忽略
                continue

    # 只保留中文部分
    sym_out = {k: v for k, v in symbols.items() if k.startswith("zh/") and v}
    ent_out = {}
    for k, v in entries.items():
        if not v or not pinyin_re.match(k):
            continue
        if all(x.startswith("zh/") for x in v):
            ent_out[k] = v
    return sym_out, ent_out


# ══════════════════════════════════════════════════════════════════
# 2. 歌词 → 音素
# ══════════════════════════════════════════════════════════════════
_TONE_DIGITS = "12345"


def _normalize_syllable(syl: str) -> str:
    s = (syl or "").strip().lower()
    for t in _TONE_DIGITS:
        s = s.replace(t, "")
    s = s.replace("ü", "v").replace("u:", "v")
    return s


def syllable_phones(syl: str, dct: DsDict) -> list[str]:
    """一个音节（拼音）→ 音素列表。查不到返回空。"""
    s = _normalize_syllable(syl)
    if not s:
        return []
    r = dct.query(s)
    return list(r) if r else []


def text_phones(text: str, dct: DsDict) -> list[str]:
    """一段歌词 → 音素列表（可能跨多个音节，音节之间不插静音）。

    优先按官方词典查拼音；汉字走 pypinyin 的 NORMAL 风格（与 OpenUtau 的
    BaseChinesePhonemizer.Romanize 一致，无声调、ü 写作 v）。
    """
    s = (text or "").strip()
    if not s:
        return []
    out: list[str] = []
    for ch in s:
        if "一" <= ch <= "鿿":
            from pypinyin import lazy_pinyin, Style
            for py in lazy_pinyin(ch, style=Style.NORMAL):
                out += syllable_phones(py, dct)
        elif ch.isalpha():
            out += syllable_phones(ch, dct)
    return out


def syllable_count(text: str) -> int:
    """一段歌词有几个音节（用于把一个音符拆成多个音节）。"""
    n = 0
    for ch in (text or ""):
        if "一" <= ch <= "鿿" or ch.isalpha():
            n += 1
    return n


# ══════════════════════════════════════════════════════════════════
# 3. 数据结构
# ══════════════════════════════════════════════════════════════════
@dataclass
class DSConfig:
    voicebank: Path = DEFAULT_VOICEBANK
    vocoder: Path = DEFAULT_VOCODER
    depth: float = 0.6            # ≤ dsconfig.max_depth
    steps: int = 20               # acoustic 扩散步数
    var_steps: int = 10           # variance 扩散步数
    use_variance: bool = True
    velocity: float = 1.0         # 速度倍率（VELC=100）
    gender: float = 0.0           # 共振峰/移调嵌入
    glide_ms: float = 30.0        # 换音滑音（不能从 0 起跳：静音段没有音高）
    cons_scale: float = 1.0       # 声母时长缩放（1.0 = 完全听模型的）
    tail_pad: float = 0.15        # 末尾静音秒数
    extra: dict = field(default_factory=dict)


@dataclass
class Note:
    text: str                     # 歌词（汉字或拼音）
    start: float                  # 秒
    dur: float                    # 秒
    midi: int
    vel: float = 1.0              # 力度（仅用于混音，不进 acoustic 的 velocity）


@dataclass
class SylNote:
    """一个音节（= 一个音符槽；一个音符写多个字时会拆成多个音节）。"""
    text: str
    start: float
    dur: float
    midi: int
    vel: float = 1.0


@dataclass
class Group:
    """词组：OpenUtau 的 phonemesPerNote。

    phones 是这一组的音素；tone 是这组的音高；
    start/end 是这一组在时间轴上的区间（毫秒，相对乐句起点）。
    """
    phones: list[str]
    tone: int
    start: float
    end: float


# ══════════════════════════════════════════════════════════════════
# 4. 分组与时长（对齐 OpenUtau DiffSingerBasePhonemizer.ProcessPart）
# ══════════════════════════════════════════════════════════════════
def ms_to_frames(durations_ms, frame_ms: float = FRAME_MS) -> list[int]:
    """OpenUtau 的 DurationsMsToFrames：累积毫秒后四舍五入到帧，再逐项求差。"""
    out: list[int] = []
    acc = 0.0
    prev = 0
    for d in durations_ms:
        if d < 0:
            raise ValueError(f"负的音素时长：{d} ms")
        acc += d
        frame = int(round(acc / frame_ms + 0.5))
        out.append(frame - prev)
        prev = frame
    return out


def build_groups(syls: list[SylNote], dct: DsDict, t0: float) -> list[Group]:
    """把音节序列切成 OpenUtau 的词组。

    官方规则（ProcessWord + ProcessPart）：
      · 一个音节里，第一个元音**之前**的部分是「声母」，归到**前一个**词组末尾；
        元音及之后的部分自己开一个词组，占满这个音符。
      · 句首的声母挂在一个只有 SP 的头词组上（留 500ms 预排）。
      · 没有元音的音节整体算本音符的内容。
    """
    n = len(syls)
    if n == 0:
        return []

    # 每音节切分：leading（声母）/ body（含元音）
    split: list[tuple[list[str], list[str]]] = []
    for s in syls:
        phones = text_phones(s.text, dct)
        vi = next((i for i, p in enumerate(phones) if dct.is_vowel(p)), None)
        if vi is None:
            split.append(([], phones))
        else:
            split.append((phones[:vi], phones[vi:]))

    # 词组时间轴（相对 t0 的毫秒）
    starts = [-PADDING_MS]
    for s in syls:
        starts.append((s.start - t0) * 1000.0)
    starts.append((syls[-1].start + syls[-1].dur - t0) * 1000.0)
    # starts[k] = 第 k 组起点；组数 = len(syls)+1（外加末尾空组）

    groups: list[Group] = []
    # 头组：SP + 第一个音节的声母
    groups.append(Group(phones=["SP"] + split[0][0], tone=syls[0].midi,
                        start=starts[0], end=starts[1]))
    for i, s in enumerate(syls):
        if i > 0:
            groups[-1].phones += split[i][0]          # 本音节声母 → 上一组末尾
        groups.append(Group(phones=list(split[i][1]), tone=s.midi,
                            start=starts[i + 1], end=starts[i + 2]))
    return groups


def group_slots(groups: list[Group]) -> list[float]:
    """每组占多少毫秒（用于喂时长模型的 word_dur）。"""
    return [g.end - g.start for g in groups]


# ══════════════════════════════════════════════════════════════════
# 5. 声库封装
# ══════════════════════════════════════════════════════════════════
class Singer:
    """加载 DiffSinger 声库（acoustic + dsdur 时长 + dsvariance + 声码器）。"""

    def __init__(self, cfg: DSConfig):
        import onnxruntime as ort
        self.cfg = cfg
        vb = Path(cfg.voicebank)
        if not vb.exists():
            raise FileNotFoundError(f"声库不存在：{vb}")
        op = ["CPUExecutionProvider"]

        # ── acoustic ──
        self.ph = json.loads((vb / "0101_qixuan_muon1_acoustic.phonemes.json").read_text(encoding="utf-8"))
        self.lang = json.loads((vb / "0101_qixuan_muon1_acoustic.languages.json").read_text(encoding="utf-8"))
        self.ac = ort.InferenceSession(str(vb / "0101_qixuan_muon1_acoustic.qixuan.onnx"), providers=op)
        self.voc = ort.InferenceSession(str(cfg.vocoder), providers=op)

        # ── dsdur：时长模型（官方只用它算时长）──
        dd = vb / "dsdur"
        self.ph_dur = json.loads((dd / "0102_qixuan_newdict_dur.phonemes.json").read_text(encoding="utf-8"))
        self.lang_dur = json.loads((dd / "0102_qixuan_newdict_dur.languages.json").read_text(encoding="utf-8"))
        self.dur_ling = ort.InferenceSession(str(dd / "0102_qixuan_newdict_dur.qixuan.linguistic.onnx"), providers=op)
        self.dur = ort.InferenceSession(str(dd / "0102_qixuan_newdict_dur.qixuan.dur.onnx"), providers=op)

        # ── dsvariance：气声/浊音 ──
        vd = vb / "dsvariance"
        self.ph_var = json.loads((vd / "0102_qixuan_muon1_multivar.phonemes.json").read_text(encoding="utf-8"))
        self.lang_var = json.loads((vd / "0102_qixuan_muon1_multivar.languages.json").read_text(encoding="utf-8"))
        self.var_ling = ort.InferenceSession(str(vd / "0102_qixuan_muon1_multivar.qixuan.linguistic.onnx"), providers=op)
        self.var = ort.InferenceSession(str(vd / "0102_qixuan_muon1_multivar.qixuan.variance.onnx"), providers=op)

        # ── 词典 ──
        self.dct = DsDict.load(dd / "dsdict-zh.yaml")

    # ── 时长模型 ────────────────────────────────────────────────
    def predict_durations(self, groups: list[Group]) -> list[float]:
        """返回每个音素的**绝对帧数**（官方 dsdur 的 ph_dur_pred）。"""
        cfg = self.cfg
        tokens = [self.ph_dur.get(p, self.ph_dur["SP"]) for g in groups for p in g.phones]
        langs = [self.lang_dur.get(p.split("/")[0], 0) if "/" in p else 0
                 for g in groups for p in g.phones]
        ph_midi = [g.tone for g in groups for _ in g.phones]
        word_div = [len(g.phones) for g in groups]
        word_dur = ms_to_frames(group_slots(groups))

        enc, masks = self.dur_ling.run(None, {
            "tokens": np.asarray([tokens], dtype=np.int64),
            "languages": np.asarray([langs], dtype=np.int64),
            "word_div": np.asarray([word_div], dtype=np.int64),
            "word_dur": np.asarray([word_dur], dtype=np.int64),
        })
        pred = self.dur.run(None, {
            "encoder_out": enc,
            "x_masks": masks,
            "ph_midi": np.asarray([ph_midi], dtype=np.int64),
        })[0].reshape(-1)

        # 声母缩放：只压「每组里第一个元音之前」的那几个音素
        if abs(cfg.cons_scale - 1.0) > 1e-6:
            pred = pred.copy()
            k = 0
            for g in groups:
                for j, p in enumerate(g.phones):
                    if not self.dct.is_vowel(p):
                        pred[k + j] *= cfg.cons_scale
                    else:
                        break
                k += len(g.phones)
        return [float(x) for x in pred]

    # ── 对齐：把预测帧数摆到音符栅格上（官方 stretch 逻辑）────────
    @staticmethod
    def _stretch(source: list[float], ratio: float, end_pos: float) -> list[float]:
        """官方 stretch()：source×ratio 铺满到 end_pos，返回各音素的起点。"""
        total = sum(source) * ratio
        start = end_pos - total
        out = []
        acc = 0.0
        for x in source:
            out.append(start + acc)
            acc += x * ratio
        return out

    def align(self, groups: list[Group], ph_frames: list[float]) -> tuple[list[float], list[float]]:
        """→ (每个音素的起始毫秒, 每个音素的时长毫秒)。

        官方规则：
          · 头组（SP + 句首声母）**保持预测的绝对时长**，整组结束于第一个音符的起点；
          · 其余每一组按比例拉伸，正好填满该组的栅格区间；
          · 头组里 SP 自己占预测出来的那几帧。
        """
        cum = [0]
        for g in groups:
            cum.append(cum[-1] + len(g.phones))
        n_phones = cum[-1]

        # positions[k] = 第 k+1 个音素的起点（官方同款索引）
        positions: list[float] = []

        # 头组：跳过 SP（索引 0），其余保持预测的绝对时长，整组结束于第一个音符的起点
        head = ph_frames[1:cum[1]]
        positions += self._stretch(head, FRAME_MS, groups[0].end)

        # 其余各组：按栅格拉伸，正好填满该组的区间
        for g in range(1, len(groups)):
            seg = ph_frames[cum[g]:cum[g + 1]]
            if not seg:
                continue
            slot = groups[g].end - groups[g].start
            ratio = slot / sum(seg) if sum(seg) > 0 else 0.0
            positions += self._stretch(seg, ratio, groups[g].end)

        if len(positions) != n_phones - 1:
            raise RuntimeError(f"对齐长度不符：positions={len(positions)} phones={n_phones}")

        # 头组 SP 的时长 = 模型给它的绝对帧数
        sp_ms = ph_frames[0] * FRAME_MS
        starts: list[float] = []
        starts.append(positions[0] - sp_ms) if positions else starts.append(groups[0].start)
        for k in range(1, n_phones):
            starts.append(positions[k - 1])

        durs: list[float] = []
        for k in range(n_phones):
            nxt = starts[k + 1] if k + 1 < n_phones else groups[-1].end
            durs.append(max(0.0, nxt - starts[k]))

        # 头部 SP（8 帧）不在这套时间轴里，它在整句之前
        head_start = starts[0] - HEAD_FRAMES * FRAME_MS
        return [head_start] + starts, [HEAD_FRAMES * FRAME_MS] + durs

    # ── f0 曲线 ─────────────────────────────────────────────────
    @staticmethod
    def _pitch_at_factory(syls: list[SylNote], glide_ms: float):
        spans = [(s.start * 1000.0, (s.start + s.dur) * 1000.0, s.midi) for s in syls]

        def f(t_ms: float) -> float:
            if not spans:
                return 60.0
            if t_ms <= spans[0][0]:
                return float(spans[0][2])
            for i, (a, b, m) in enumerate(spans):
                if a <= t_ms < b:
                    if i + 1 < len(spans) and glide_ms > 0:
                        ramp = b - glide_ms
                        if t_ms >= ramp:
                            frac = (t_ms - ramp) / glide_ms
                            return float(m + (spans[i + 1][2] - m) * frac)
                    return float(m)
            return float(spans[-1][2])

        return f

    def f0_curve(self, syls: list[SylNote], total: int, t0_ms: float):
        """→ (Hz 曲线, MIDI 半音曲线)。"""
        pitch_at = self._pitch_at_factory(syls, self.cfg.glide_ms)
        semis = np.array([pitch_at(t0_ms + i * FRAME_MS) for i in range(total)],
                         dtype=np.float32)
        hz = (440.0 * np.power(2.0, (semis - 69.0) / 12.0)).astype(np.float32)
        return hz, semis

    # ── 主渲染 ──────────────────────────────────────────────────
    def render_phrase(self, syls: list[SylNote]) -> tuple[np.ndarray, float]:
        """渲染一个乐句 → (wav, 起始绝对秒)。"""
        cfg = self.cfg
        t0 = syls[0].start
        groups = build_groups(syls, self.dct, t0)
        ph_frames = self.predict_durations(groups)

        # 音素时间轴（含头部 8 帧 SP）
        starts, durs = self.align(groups, ph_frames)
        phone_list: list[str] = []
        for g in groups:
            phone_list += g.phones
        # 对齐结果的第一项是头部 SP 的起点
        head_start_ms = starts[0]
        phone_starts = starts[1:]
        phone_durs = durs[1:]

        # acoustic 的分段：头部 SP + 每个音素 + 尾部 SP
        seg_dur_ms = [HEAD_FRAMES * FRAME_MS] + phone_durs + [TAIL_FRAMES * FRAME_MS]
        durations = ms_to_frames(seg_dur_ms)
        seg_names = ["SP"] + phone_list + ["SP"]
        tokens = [self.ph.get(p, self.ph["SP"]) for p in seg_names]
        langs = [self.lang.get(p.split("/")[0], 0) if "/" in p else 0 for p in seg_names]
        total = sum(durations)

        # f0：从头部 SP 的起点开始采样
        hz, semis = self.f0_curve(syls, total, t0 * 1000.0 + head_start_ms)

        # 静音段（SP）的 f0 必须为 0：DiffSinger 训练数据里静音就是静音（f0=0），
        # 喂持续音高会让模型在 SP 段也"唱"出来，形成一层和人声一样响的嗡声。
        sp_mask = np.zeros(total, dtype=bool)
        pos = 0
        for name, d in zip(seg_names, durations):
            if name == "SP":
                sp_mask[pos:pos + d] = True
            pos += d
        hz = np.where(sp_mask, 0.0, hz)

        # 气声 / 浊音：dsvariance（不做 sigmoid，夹 [-96,0]；retake 全 True）
        if cfg.use_variance:
            tk = [self.ph_var.get(p, self.ph_var["SP"]) for p in seg_names]
            enc, _ = self.var_ling.run(None, {
                "tokens": np.asarray([tk], dtype=np.int64),
                "languages": np.asarray([langs], dtype=np.int64),
                "ph_dur": np.asarray([durations], dtype=np.int64),
            })
            br, vo = self.var.run(None, {
                "encoder_out": enc,
                "ph_dur": np.asarray([durations], dtype=np.int64),
                "pitch": semis.reshape(1, -1).astype(np.float32),
                "breathiness": np.zeros((1, total), dtype=np.float32),
                "voicing": np.zeros((1, total), dtype=np.float32),
                "retake": np.ones((1, total, 2), dtype=bool),
                "steps": np.array(cfg.var_steps, dtype=np.int64),
            })
            br = np.clip(br.reshape(-1), -96.0, 0.0).astype(np.float32)
            vo = np.clip(vo.reshape(-1), -96.0, 0.0).astype(np.float32)
        else:
            br = np.full(total, -12.0, dtype=np.float32)
            vo = np.full(total, -4.0, dtype=np.float32)

        mel = self.ac.run(None, {
            "tokens": np.asarray([tokens], dtype=np.int64),
            "languages": np.asarray([langs], dtype=np.int64),
            "durations": np.asarray([durations], dtype=np.int64),
            "f0": hz.reshape(1, -1).astype(np.float32),
            "breathiness": br.reshape(1, -1).astype(np.float32),
            "voicing": vo.reshape(1, -1).astype(np.float32),
            "gender": np.full((1, total), cfg.gender, dtype=np.float32),
            "velocity": np.full((1, total), cfg.velocity, dtype=np.float32),
            "depth": np.array(cfg.depth, dtype=np.float32),
            "steps": np.array(cfg.steps, dtype=np.int64),
        })[0]

        wav = self.voc.run(None, {
            "mel": mel.astype(np.float32),
            "f0": hz.reshape(1, -1).astype(np.float32)})[0].reshape(-1)
        wav = wav[:total * HOP]
        # 整句在时间轴上的起点（相对绝对秒）
        abs_start = t0 + head_start_ms / 1000.0
        return wav.astype(np.float32), abs_start

    def render(self, notes: list[Note], wav_out: str | Path | None = None,
               debug: bool = False, gain_db: float = 0.0,
               align_zero: bool = False,
               manifest_out: str | Path | None = None) -> np.ndarray:
        """渲染一整首人声（自动按休止切分乐句）。

        乐句可以早于第一个音符开始（句首要留 500ms 给声母），所以输出缓冲从
        min(0, 各乐句起点) 起算，不能把句首那截裁掉。

        **分轨混音必须看时间基准**：默认输出的第 0 个样本对应绝对时间 `t_min`，
        而 `t_min` 通常是 −0.5s（句首预排）。直接把这条 WAV 从 0 秒贴到伴奏上，
        人声会整体**晚 500ms**。`align_zero=True` 会把缓冲挪到绝对 0 秒，
        并把真实偏移写进 manifest。
        """
        syls = _notes_to_syls(notes)
        if not syls:
            return np.zeros(0, dtype=np.float32)

        phrases = _split_phrases(syls)
        rendered = []
        for ph in phrases:
            wav, abs_start = self.render_phrase(ph)
            rendered.append((abs_start, wav))
            if debug:
                print(f"  乐句 {len(ph)} 音节 / {len(wav)/SR:.2f}s @ {abs_start:.3f}s")

        t_min = min([0.0] + [a for a, _ in rendered])
        t_max = max([a + len(w) / SR for a, w in rendered] +
                    [max(s.start + s.dur for s in syls)]) + self.cfg.tail_pad
        out = np.zeros(int((t_max - t_min) * SR) + SR, dtype=np.float32)

        for abs_start, wav in rendered:
            i0 = int(round((abs_start - t_min) * SR))
            j = min(len(out), i0 + len(wav))
            if j > i0:
                out[i0:j] += wav[:j - i0]

        if gain_db:
            out = out * (10.0 ** (gain_db / 20.0))

        # 对齐：把"样本 0 对应的绝对时间"挪到 0 秒（正偏移补静音，负偏移裁头）。
        raw_start_s = float(t_min)
        if align_zero:
            shift = int(round(-t_min * SR))
            if shift > 0:
                out = np.concatenate([np.zeros(shift, dtype=np.float32), out])
            elif shift < 0:
                out = out[-shift:]
        start_offset_s = 0.0 if align_zero else raw_start_s

        if wav_out:
            import soundfile as sf
            sf.write(str(wav_out), out, SR)
        if manifest_out:
            Path(manifest_out).write_text(json.dumps({
                "sample_rate": SR,
                "start_offset_s": start_offset_s,
                "raw_start_s": raw_start_s,
                "aligned": bool(align_zero),
                "duration_s": round(len(out) / SR, 6),
                "notes": len(notes),
                "engine": "diffsinger",
            }, ensure_ascii=False, indent=2), encoding="utf-8")
        return out


# ══════════════════════════════════════════════════════════════════
# 6. 音符整理
# ══════════════════════════════════════════════════════════════════
def _notes_to_syls(notes: list[Note]) -> list[SylNote]:
    """一个音符写多个字时，按字数把时长均分成多个音节。"""
    out: list[SylNote] = []
    for n in notes:
        cnt = syllable_count(n.text)
        if cnt <= 1:
            out.append(SylNote(n.text, n.start, n.dur, n.midi, n.vel))
            continue
        # 取前 cnt 个音节字符
        chars = [c for c in n.text if ("一" <= c <= "鿿") or c.isalpha()][:cnt]
        step = n.dur / cnt
        for i, c in enumerate(chars):
            out.append(SylNote(c, n.start + i * step, step, n.midi, n.vel))
    return out


def _split_phrases(syls: list[SylNote], gap: float = 1e-4) -> list[list[SylNote]]:
    """按休止切分乐句（OpenUtau 也是按乐句渲染的）。"""
    phrases: list[list[SylNote]] = []
    cur: list[SylNote] = []
    for s in syls:
        if cur and s.start - (cur[-1].start + cur[-1].dur) > gap:
            phrases.append(cur)
            cur = []
        cur.append(s)
    if cur:
        phrases.append(cur)
    return phrases


# ══════════════════════════════════════════════════════════════════
# 7. 从曲谱取音符与歌词
# ══════════════════════════════════════════════════════════════════
def load_vocal_notes(md_path: str | Path, lyrics_file: str | Path | None = None,
                      inst_id: int | None = None):
    """读曲谱 → (notes, meta)。歌词优先取「## 人声段」，否则读 lyrics_file。"""
    from ms import io as ms_io
    md_path = Path(md_path)
    doc = ms_io.load(md_path)

    # 歌词：event_id → text（来自「## 人声段」）
    seg_by_event: dict[str, str] = {}
    for s in (getattr(doc, "segments", []) or []):
        if getattr(s, "event_id", "") and getattr(s, "text", ""):
            seg_by_event[s.event_id] = s.text

    events = sorted(doc.events, key=lambda e: (e.onset_us, e.release_us))

    # 选人声音符：① 有人声段就用带段的事件；② 否则按乐器类型（soprano/voice/vocal）
    if inst_id is not None:
        evs = [e for e in events if e.instrument_id == inst_id]
    elif seg_by_event:
        evs = [e for e in events if e.id in seg_by_event]
    else:
        vocal_types = ("soprano", "voice", "vocal")
        by_index = {idx + 1: i for idx, i in enumerate(doc.instruments)}
        hit = {i.id for i in doc.instruments if i.type in vocal_types}
        evs = [e for e in events
               if by_index.get(e.instrument_id) and by_index[e.instrument_id].id in hit
               or (e.instrument_id in hit)]
        if not evs:
            evs = events

    notes: list[Note] = []
    for e in evs:
        text = seg_by_event.get(e.id, "")
        if not text and lyrics_file is None:
            continue                       # 没有歌词的音不唱
        notes.append(Note(text=text,
                          start=e.onset_us / 1e6,
                          dur=(e.release_us - e.onset_us) / 1e6,
                          midi=int(e.pitch.semitone),
                          vel=((e.dynamics.permille or 1000) / 1000.0) if e.dynamics else 1.0))

    # 歌词文件：按行补齐（空行 = 休止，该音不唱）
    if lyrics_file:
        lines = Path(lyrics_file).read_text(encoding="utf-8").splitlines()
        out = []
        for n, ln in zip(notes, lines):
            ln = ln.strip()
            if ln:
                n.text = ln
                out.append(n)
        notes = out
    meta = {"events": len(evs), "lyric_from": "人声段" if seg_by_event else "外部文件"}
    return notes, meta


# ══════════════════════════════════════════════════════════════════
# 8. CLI
# ══════════════════════════════════════════════════════════════════
def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="DiffSinger 中文人声渲染（曲谱 → WAV）")
    ap.add_argument("score", help="曲谱 .md")
    ap.add_argument("-o", "--out", required=True, help="输出 WAV")
    ap.add_argument("--lyrics", help="歌词文件：一行一个音节，空行=休止")
    ap.add_argument("--voicebank", default=str(DEFAULT_VOICEBANK))
    ap.add_argument("--vocoder", default=str(DEFAULT_VOCODER))
    ap.add_argument("--inst", type=int, default=None, help="主唱乐器 id")
    ap.add_argument("--steps", type=int, default=20)
    ap.add_argument("--var-steps", type=int, default=10)
    ap.add_argument("--depth", type=float, default=0.6)
    ap.add_argument("--no-variance", action="store_true")
    ap.add_argument("--velocity", type=float, default=1.0)
    ap.add_argument("--glide-ms", type=float, default=30.0)
    ap.add_argument("--cons-scale", type=float, default=1.0,
                    help="声母时长缩放（1.0=听时长模型的）")
    ap.add_argument("--debug", action="store_true")
    ap.add_argument("--gain-db", type=float, default=0.0, help="整体增益 dB（混音用）")
    ap.add_argument("--guide-midi", help="同时导出人声引导 MIDI（音符+歌词）")
    ap.add_argument("--align-zero", action="store_true",
                    help="把样本 0 对齐到曲谱 0 秒（分轨混音必须加；否则人声晚 500ms）")
    ap.add_argument("--manifest", help="输出时间基准清单 JSON（默认 <out>.json）")
    args = ap.parse_args(argv)

    notes, meta = load_vocal_notes(args.score, args.lyrics, args.inst)
    if not notes:
        print("没有可唱的人声音符", file=sys.stderr)
        return 2
    cfg = DSConfig(voicebank=Path(args.voicebank), vocoder=Path(args.vocoder),
                   depth=args.depth, steps=args.steps, var_steps=args.var_steps,
                   use_variance=not args.no_variance, velocity=args.velocity,
                   glide_ms=args.glide_ms, cons_scale=args.cons_scale)
    singer = Singer(cfg)
    out_path = Path(args.out)
    manifest = Path(args.manifest) if args.manifest else out_path.with_suffix(".json")
    wav = singer.render(notes, wav_out=out_path, debug=args.debug, gain_db=args.gain_db,
                        align_zero=args.align_zero, manifest_out=manifest)
    pk = float(abs(wav).max()) if len(wav) else 0.0
    rms = float(np.sqrt((wav.astype(np.float64) ** 2).mean())) if len(wav) else 0.0
    print(f"人声 {len(notes)} 音 / {len(wav)/SR:.2f}s  峰值 {pk:.3f}  有效值 {rms:.4f}"
          f"  → {args.out}  ({meta})")

    if args.guide_midi:
        import mido
        mid = mido.MidiFile(ticks_per_beat=480)
        tr = mido.MidiTrack()
        mid.tracks.append(tr)
        for n in notes:
            tr.append(mido.Message("note_on", note=n.midi, velocity=int(80 * n.vel),
                                   time=0))
        mid.save(args.guide_midi)
        print(f"引导 MIDI → {args.guide_midi}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
