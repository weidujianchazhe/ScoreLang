# -*- coding: utf-8 -*-
"""ACV 采样拼接后端：段级语义 + 真人音色。

分工：
    sing_score（前端，段级绝对时间/声调/颤音） → acv_phonemes（翻成 ACV 音素）
    → acv_bank（挑真实录音单元） → 本模块（TD-PSOLA 对时对音高后拼接）

**为什么是 TD-PSOLA 而不是「重采样」**：重采样把共振峰一起搬走，男性声库抬 5 个半音
就变童声。TD-PSOLA 只改「基音标记的间隔」，每颗颗粒原样取自录音，共振峰原地不动。
代价是改动越大越有金属味，所以选单元时**先把原生基频挑近**（见 acv_bank.choose）。

三条实现要点（改代码前必读）：

1. **颗粒不重采样**，只按合成周期摆位置。窗口 2T（源周期），汉宁窗；
   合成步长 T_out 与源 T 不等时叠加和不是常数 1，用 wsum 除回去。
2. **周期估计取「第一个够高的自相关峰」**，否则 220 Hz 会被认成 110 Hz
   （听感整整低一个八度）——这是 acv_bank.period_samples 里的注释。
3. **单元之间做 sin²/cos² 交叉淡化**（默认 6 ms）：两段相邻单元的淡化区间在时间上
   对齐，sin²+cos²≡1，接缝处电平不会塌。用线性淡化会塌 3 dB。
"""
from __future__ import annotations

import numpy as np

SR = 44100
CF = 264            # 交叉淡化 6 ms @44.1k

# 角色增益：元音最响，声母/韵尾略收（和共振峰后端保持同一套相对关系）
GAIN = {"initial": 0.62, "medial": 0.92, "nucleus": 1.0, "coda": 0.85}
TARGET_RMS = 0.11


# ── 基音标记与 TD-PSOLA ────────────────────────────────────────────────
def _marks(x, T: int) -> np.ndarray:
    """在 |x| 的局部峰上按周期 T 布标记（每个标记 = 一个基音脉冲中心）。"""
    env = np.abs(x)
    n = len(env)
    if n <= T + 2:
        return np.array([n // 2], dtype=int)
    start = int(np.argmax(env[:T]))
    out = []
    p = start
    q = max(1, T // 4)
    while p < n:
        a, b = max(0, p - q), min(n, p + q + 1)
        if b > a:
            p = a + int(np.argmax(env[a:b]))
        out.append(p)
        p += T
    return np.array(out, dtype=int)


def _psola(x, sr: int, f0_out, out_len: int, T: int | None = None) -> np.ndarray:
    """把 x 拉/压到 out_len，同时把基频改成 f0_out（逐输出采样点，Hz）。"""
    from acv_bank import period_samples

    n = len(x)
    if out_len <= 0:
        return np.zeros(0)
    if n <= 0:
        return np.zeros(out_len)
    T = T or period_samples(x, sr)
    if not T or T < 6:                       # 清音/估不出：退回 OLA
        return _ola(x, out_len)

    f0 = np.asarray(f0_out, dtype=np.float64)
    if len(f0) < out_len:
        f0 = np.pad(f0, (0, out_len - len(f0)), mode="edge")
    marks = _marks(x, T)
    if len(marks) < 2:
        return _ola(x, out_len)

    half = T
    ratio = n / float(out_len)
    y = np.zeros(out_len + 8 * half + 4)
    ws = np.zeros_like(y)
    pos = 0.0
    while pos < out_len:
        i = min(int(pos), out_len - 1)
        T_out = sr / float(np.clip(f0[i], 40.0, 1200.0))
        src = (pos + 0.5 * T_out) * ratio
        k = int(np.searchsorted(marks, src))
        k = min(max(k, 0), len(marks) - 1)
        if k > 0 and (src - marks[k - 1]) < (marks[k] - src):
            k -= 1
        a = marks[k] - half
        # 颗粒 = 恰好两个源周期；**必须重采样到两个输出周期**。
        # 不重采样（颗粒长度固定 2T_src、步长 T_out）会让相邻颗粒相位对不上，
        # 叠加后奇数谐波抵消，实测基频**掉一个八度**（220 而非 440）。
        Lg = max(8, int(round(2 * T_out)))
        g0, g1 = max(0, a), min(n, a + 2 * half)
        grain = np.zeros(2 * half)
        if g1 > g0:
            grain[g0 - a:g1 - a] = x[g0:g1]
        gi = np.interp(np.linspace(0, 2 * half - 1, Lg),
                       np.arange(2 * half), grain)
        w = np.hanning(Lg)
        j0 = int(round(pos)) - Lg // 2
        p0, p1 = max(0, j0), min(len(y), j0 + Lg)
        if p1 > p0:
            y[p0:p1] += gi[p0 - j0:p1 - j0] * w[p0 - j0:p1 - j0]
            ws[p0:p1] += w[p0 - j0:p1 - j0]
        pos += T_out

    out = np.array(y[:out_len], dtype=np.float64)
    w = ws[:out_len]
    ok = w > 1e-3
    out[ok] /= w[ok]
    return out


def _ola(x, out_len: int, frame: int = 384) -> np.ndarray:
    """清音/无基频的时长规整：汉宁窗重叠相加，不做相关对齐（噪声段不需要）。"""
    n = len(x)
    if n <= 0:
        return np.zeros(out_len)
    if out_len <= 1:
        return np.zeros(0)
    w = np.hanning(frame)
    y = np.zeros(out_len + frame)
    ws = np.zeros_like(y)
    ratio = out_len / float(n)
    hop_out = frame // 2
    hop_in = max(1, int(round(hop_out / max(ratio, 1e-6))))
    o = i = 0
    while o < out_len:
        seg = x[i:i + frame]
        if len(seg) < frame:
            seg = np.pad(seg, (0, frame - len(seg)))
        m = min(frame, len(y) - o)
        if m <= 0:
            break
        y[o:o + m] += seg[:m] * w[:m]
        ws[o:o + m] += w[:m]
        o += hop_out
        i += hop_in
        if i >= n - 1:
            i = max(0, n - frame)            # 用完就停在尾巴，不循环（循环会有音高感）
    out = np.array(y[:out_len], dtype=np.float64)
    k = ws[:out_len] > 1e-3
    out[k] /= ws[:out_len][k]
    return out


def _fade(x, head: int, tail: int) -> np.ndarray:
    """sin² 淡入 / cos² 淡出（相邻两段对齐时 sin²+cos²≡1）。"""
    n = len(x)
    if n == 0:
        return x
    head, tail = min(head, n // 2), min(tail, n // 2)
    if head > 0:
        t = np.linspace(0, np.pi / 2, head)
        x[:head] *= np.sin(t) ** 2
    if tail > 0:
        t = np.linspace(0, np.pi / 2, tail)
        x[-tail:] *= np.cos(t) ** 2
    return x


# ── 主渲染 ────────────────────────────────────────────────────────────
def render(sch, bank, *, sr: int = SR, tone_semis: float = 1.2,
           vibrato_semis: float = 0.32, tail_s: float = 0.4,
           issues: list | None = None) -> np.ndarray:
    """Schedule + Bank → 单声道 float32（峰值 0.9）。"""
    import acv_phonemes as acv
    import sing_score as ss

    n_total = int(max(sch.total_us, 1) / 1e6 * sr) + int(tail_s * sr)
    buf = np.zeros(n_total, dtype=np.float64)
    if not sch.notes:
        return buf.astype(np.float32)

    issues = issues if issues is not None else []
    for note in sch.notes:
        i0 = int(round(note.onset_us / 1e6 * sr))
        i1 = max(i0 + 64, min(int(round(note.end_us / 1e6 * sr)), n_total))
        n = i1 - i0
        vib = vibrato_semis if note.dur_us > 420_000 else 0.0
        semis = ss.semitone_track(note, n, tone_semis=tone_semis,
                                  vibrato_semis=vib, sr=sr)
        f0 = 440.0 * np.power(2.0, (semis - 69.0) / 12.0)
        units = acv.ms_to_acv(note.phones)
        if not units:
            continue
        nb = np.zeros(n + 2 * CF, dtype=np.float64)
        prev_ph = ""
        for k, u in enumerate(units):
            a = int(round((u.start_us - note.onset_us) / 1e6 * sr)) + CF
            b = int(round((u.end_us - note.onset_us) / 1e6 * sr)) + CF
            a, b = max(0, a), min(len(nb), b)
            L = b - a
            if L < 8:
                continue
            nxt_ph = units[k + 1].phone if k + 1 < len(units) else ""
            mid = float(np.median(f0[max(0, a - CF):max(1, b - CF)]))
            pick = bank.choose(u.phone, prev=prev_ph, nxt=nxt_ph,
                              want_s=L / sr, f0=mid)
            if pick is None:
                issues.append(f"{note.event_id}: 库里没有音素 {u.phone}")
                continue
            prev_ph = u.phone
            src = bank.audio(pick)
            seg = (_psola(src, sr, f0[max(0, a - CF):max(1, b - CF)], L)
                   if pick.voiced else _ola(src, L))
            if len(seg) < L:
                seg = np.pad(seg, (0, L - len(seg)))
            r = float(np.sqrt(np.mean(seg * seg)))
            kind = u.from_kinds[0] if u.from_kinds else ""
            amp = (TARGET_RMS / r if r > 1e-6 else 0.0) * GAIN.get(kind, 0.9)
            if note.dynamics and note.dynamics != 1000:
                amp *= min(1.6, max(0.35, (note.dynamics / 1000.0) ** 0.7))
            seg = _fade(seg[:L] * amp, CF // 2, CF // 2)
            # 相邻单元在 CF 区间重叠：前一段的淡出与后一段的淡入时间对齐
            s = a - CF // 2
            p0, p1 = max(0, s), min(len(nb), s + L)
            nb[p0:p1] += seg[p0 - s:p1 - s]

        # 音头/音尾：转音给 30 ms 起音，普通音 10 ms；尾巴 14 ms
        core = nb[CF:CF + n]
        pk = float(np.abs(core).max())
        if pk < 1e-7:
            continue
        core *= 1.0 / pk
        head = int((0.030 if note.turn else 0.010) * sr)
        core = _fade(core.copy(), head, int(0.014 * sr))
        buf[i0:i0 + n] += core[:n]

    peak = float(np.abs(buf).max())
    if peak > 1e-9:
        buf *= 0.9 / peak
    return buf.astype(np.float32)
