# -*- coding: utf-8 -*-
"""共振峰后端：把 `sing_score.Schedule` 出声。

**做法**：声门脉冲串激励 + 三个共振峰的脉冲响应叠加（Klatt 的「脉冲响应」路线）。
每来一个声门周期，就往缓冲里叠一个「已带共振峰」的波形：

    h_i[n] = r_i^n · sin(θ_i n) / sin θ_i        r_i = exp(-π·bw_i/sr)
    pulse  = Σ A_i · h_i[n]                      n = 0 .. 周期

这样做的三个好处，正好对上我们的格式：

  ① **段级时间是真的**：每段的起止样本直接决定共振峰从哪变到哪，不做等比缩放；
  ② **协同发音是连续的**：共振峰轨迹逐样本插值，段与段之间不会「切开」；
  ③ **声调是整音一条线**：F0 从 `sing_score.semitone_track` 来，段只决定局部斜率。

音色定位：**可懂、可校验、明显是合成的**。它不是成品音色，是「格式的听诊器」——
写完谱立刻能听出段切得对不对、韵尾有没有、三声是不是走反了。
成品仍建议 SynthV（`vocal_guide_midi.py`）。
"""
from __future__ import annotations

import zlib

import numpy as np

SR = 44100

# 共振峰带宽（Hz）：太窄（80/100/140）时 F0 一高就只剩一两根谐波顶着，
# 听着像哨子/风琴；放宽到 110/135/190 包络才连成「元音」而不是「峰」。
FORMANT_BW = (110.0, 135.0, 190.0)
# 三个共振峰的相对强度（Klatt 常用比例）
FORMANT_AMP = (1.0, 0.55, 0.28)

# 清音噪声的中心频率与带宽（按部位）
NOISE_BAND = {
    "bilabial": (900, 1400),
    "labiodental": (4200, 2600),
    "alveolar": (6200, 2600),
    "retroflex": (3400, 1800),
    "palatal": (4600, 2200),
    "velar": (1900, 1400),
}
# 送气噪声
ASPIRATION_BAND = (1800, 2400)


def _ir(f: float, bw: float, n: int, sr: int) -> np.ndarray:
    """二阶共振器的脉冲响应（单位冲激进入后的振铃）。"""
    f = float(np.clip(f, 80.0, sr * 0.45))
    bw = float(np.clip(bw, 20.0, 2000.0))
    r = np.exp(-np.pi * bw / sr)
    th = 2 * np.pi * f / sr
    tt = np.arange(max(1, n), dtype=np.float64)
    return (r ** tt) * np.sin(th * tt) / max(np.sin(th), 1e-6)


def _source_tilt(freqs: np.ndarray, fc: float = 650.0,
                 order: float = 1.2) -> np.ndarray:
    """声门源频谱倾斜：1/(1+(f/fc)^order)。

    这里是**两次实测**换来的参数：
      · 不倾斜（冲激频谱平）→ 又薄又尖，像哨子；
      · fc=320 / −12 dB/oct → 1.5 kHz 以上只剩 −30 dB，元音糊成一团（听感「捂着嘴」）。
    语音的整体滚降约 −6 dB/oct（声门 −12 加上唇辐射 +6），
    所以 fc 要取到 650 附近、斜率 1.2 左右，F3/F4 才有能量。
    """
    return 1.0 / (1.0 + (freqs / fc) ** order)


def _formant_mag(freqs: np.ndarray, formants, sr: int) -> np.ndarray:
    """三个二阶共振器串联的幅频响应 |H(f)|。

    `freqs` 与 `formants` 的第 0 维会一起广播——既可以一次算一个频率，
    也可以在帧网格上**逐帧换共振峰**一次算完（渲染主路径）。
    """
    freqs = np.asarray(freqs, dtype=np.float64)
    w = 2.0 * np.pi * freqs / sr
    mag = np.ones_like(w)
    f3 = np.asarray(formants, dtype=np.float64)
    if f3.ndim == 1:
        f3 = np.tile(f3, (len(w), 1))
    for j, bw in enumerate(FORMANT_BW):
        f = np.clip(f3[:, j], 80.0, sr * 0.45)
        r = np.exp(-np.pi * bw / sr)
        th = 2.0 * np.pi * f / sr
        re = 1.0 - 2.0 * r * np.cos(th) * np.cos(w) + r * r * np.cos(2 * w)
        im = 2.0 * r * np.cos(th) * np.sin(w) - r * r * np.sin(2 * w)
        mag *= 1.0 / np.sqrt(re * re + im * im + 1e-12)
    return mag


def _harmonic_span(out: np.ndarray, a: int, b: int, semis: np.ndarray,
                   fmts: np.ndarray, amp: float, phases: np.ndarray,
                   phase: np.ndarray, sr: int = SR) -> None:
    """谐波叠加：声门源频谱 × 共振峰响应，帧率上算幅度。

    比「冲激激励 + 时域共振」强在两点：F0/F1 附近有能量（不薄），
    每个谐波的幅度可精确控制（元音之间的强弱关系保得住）。
    """
    n = b - a
    if n < 16:
        return
    hop = 128
    nfr = max(2, n // hop + 1)
    idx = np.minimum(np.arange(nfr) * hop, n - 1)
    f0 = np.clip(440.0 * np.power(2.0, (semis[idx] - 69.0) / 12.0), 45.0, sr * 0.45)
    fmax = min(5200.0, sr * 0.45)
    H = int(np.clip(np.floor(fmax / float(np.min(f0))), 8, 56))

    fframes = fmts[idx]                      # (nfr, 3)
    acc = np.zeros(n, dtype=np.float64)
    xs = np.arange(n)
    for h in range(1, H + 1):
        fh = f0 * h
        if float(np.min(fh)) > fmax:
            break
        mag = _formant_mag(fh, fframes, sr) * _source_tilt(fh)
        mag *= np.clip((fmax - fh) / (0.15 * fmax), 0.0, 1.0)
        if float(mag.max()) <= 1e-9:
            continue
        # 注意：**不能按谐波各自归一化**。那样每个谐波等响，频谱包络被抹平，
        # 元音就退化成嗡声（实测频谱质心 3.1 kHz，正常 /a/ 应在 800 Hz 附近）。
        acc += np.interp(xs, idx, mag) * np.sin(h * phase + phases[h % len(phases)])
    m = float(np.abs(acc).max())
    if m > 1e-9:
        out[a:b] += (amp * acc / m * 0.9).astype(np.float32)


def _band_noise(n: int, center: float, bw: float, sr: int,
                rng: np.random.Generator) -> np.ndarray:
    """高斯带通噪声（频域一次成型，无相位问题）。"""
    x = rng.standard_normal(max(2, n))
    X = np.fft.rfft(x)
    freqs = np.fft.rfftfreq(len(x), 1.0 / sr)
    mask = np.exp(-0.5 * ((freqs - center) / max(1.0, bw * 0.5)) ** 2)
    return np.fft.irfft(X * mask, n=len(x))


def _unvoiced_span(out: np.ndarray, a: int, b: int, phone, amp: float,
                   rng: np.random.Generator, sr: int = SR) -> None:
    """清声母：爆破 / 摩擦 / 塞擦，按部位给噪声带。"""
    n = b - a
    if n <= 2:
        return
    center, bw = NOISE_BAND.get(phone.place, (3500, 2000))
    manner = phone.manner or "fricative"
    if manner == "plosive":
        close = int(n * 0.42)                       # 成阻（静音）
        burst = min(max(4, int(0.010 * sr)), n - close)
        if burst > 4:
            noise = _band_noise(burst, center, bw, sr, rng)
            noise = noise / (np.abs(noise).max() or 1.0)
            out[a + close:a + close + burst] += (0.50 * noise * amp).astype(np.float32)
        if phone.aspirated:
            r = n - close - burst
            if r > 8:
                asp = _band_noise(r, ASPIRATION_BAND[0], ASPIRATION_BAND[1], sr, rng)
                asp = asp / (np.abs(asp).max() or 1.0)
                env = np.linspace(0.55, 0.12, r)
                out[a + close + burst:a + n] += (0.22 * asp * env * amp).astype(np.float32)
    elif manner == "affricate":
        burst = min(max(4, int(0.014 * sr)), n)
        noise = _band_noise(n, center, bw * 1.2, sr, rng)
        noise = noise / (np.abs(noise).max() or 1.0)
        env = np.exp(-np.linspace(0.0, 3.2, n))
        env[:burst] = 1.0
        out[a:a + n] += (0.42 * noise * env * amp).astype(np.float32)
    else:                                            # fricative
        noise = _band_noise(n, center, bw, sr, rng)
        noise = noise / (np.abs(noise).max() or 1.0)
        env = np.linspace(0.8, 1.0, n)
        k = max(2, min(n // 4, int(0.008 * sr)))
        env[:k] *= np.linspace(0.0, 1.0, k)
        out[a:a + n] += (0.28 * noise * env * amp).astype(np.float32)


def _fade(x: np.ndarray, head: int, tail: int) -> np.ndarray:
    n = len(x)
    head, tail = min(max(0, head), n), min(max(0, tail), n)
    if head > 1:
        x[:head] *= 0.5 - 0.5 * np.cos(np.pi * np.arange(head) / head)
    if tail > 1:
        x[-tail:] *= 0.5 + 0.5 * np.cos(np.pi * np.arange(tail) / tail)
    return x


# 浊音的相对强度：元音最响，鼻音/边音次之（约 −5 dB）
VOICED_AMP = {"initial": 0.55, "medial": 0.9, "nucleus": 1.0, "coda": 0.8}


def render(sch, *, sr: int = SR, tone_semis: float = 1.2,
           vibrato_semis: float = 0.32, tail_s: float = 0.4) -> np.ndarray:
    """Schedule → 单声道 float32 波形（峰值归一到 0.9）。"""
    import sing_score as ss

    n_total = int(max(sch.total_us, 1) / 1e6 * sr) + int(tail_s * sr)
    buf = np.zeros(n_total, dtype=np.float32)
    if not sch.notes:
        return buf

    phase_carry = 0.0
    for note in sch.notes:
        i0 = int(round(note.onset_us / 1e6 * sr))
        i1 = max(i0 + 64, min(int(round(note.end_us / 1e6 * sr)), n_total))
        n = i1 - i0
        if n < 8:
            continue
        vib = vibrato_semis if note.dur_us > 420_000 else 0.0
        semis = ss.semitone_track(note, n, tone_semis=tone_semis,
                                  vibrato_semis=vib, sr=sr)
        fmts = ss.formant_track(note, n, sr=sr)
        rng = np.random.default_rng(zlib.crc32(note.event_id.encode()) & 0xFFFF)
        # 同一音内所有段共用一组初相，段与段之间不会相位打架
        phases = rng.uniform(0.0, 2 * np.pi, 64)
        # 相位在**整音**上连续（不是每段从 0 起）：段边界才不会「咔」
        rate = 440.0 * np.power(2.0, (semis - 69.0) / 12.0)
        phase = phase_carry + 2.0 * np.pi * np.cumsum(rate) / sr
        phase_carry = float(phase[-1]) if len(phase) else phase_carry
        nb = np.zeros(n, dtype=np.float32)

        for p in note.phones:
            a = max(0, int(round((p.start_us - note.onset_us) / 1e6 * sr)))
            b = min(n, int(round((p.end_us - note.onset_us) / 1e6 * sr)))
            if b <= a:
                continue
            unvoiced = (p.kind == "initial" and not p.voiced
                        and p.manner in ("plosive", "fricative", "affricate"))
            if unvoiced:
                _unvoiced_span(nb, a, b, p, 1.0, rng, sr)
            else:
                _harmonic_span(nb, a, b, semis[a:b], fmts[a:b],
                               VOICED_AMP.get(p.kind, 0.8), phases, phase[a:b], sr)

        pk = float(np.abs(nb).max())
        if pk < 1e-6:                     # 整音清音（罕见）：保持原样
            buf[i0:i1] += nb
            continue
        nb *= 1.0 / pk
        head = int((0.030 if note.turn else 0.010) * sr)
        tail = int(0.012 * sr)
        buf[i0:i1] += _fade(nb, head, tail)

    peak = float(np.abs(buf).max())
    if peak > 1e-9:
        buf *= 0.9 / peak
    return buf.astype(np.float32)
