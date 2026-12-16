# -*- coding: utf-8 -*-
"""ACV-001 采样库索引：把 1309 个分段 wav + HTK 标注变成可检索的音素单元表。

**数据集长什么样**（v1.0_segment / cn 分卷，424 MB rar → 757 MB 展开）：

```
cn/labs/001_seg000.lab   HTK：`start end phone`，单位 100ns
cn/wavs/001_seg000.wav   16bit 44.1k 单声道，与 lab 一一对应
cn/ds/001_seg000.ds      JSON：f0_seq（5ms 一帧）+ note_dur/note_seq
cn/transcriptions.csv    ph_seq / ph_dur / note_seq 汇总表
cn/songlist.txt          54 首
```

**为什么不用 transcription.csv**：`ph_seq`/`ph_dur` 是浮点秒，累加会漂
（0.1925+0.36+0.09… 四舍五入到 5 位）；`.lab` 是整数 100ns，边界严格相加等于总长。
切采样要的是**采样点级边界**，所以时间只认 `.lab`。

建库只管索引，不搬音频：单元 = (哪个 wav, 起, 止, 前后文, 是否浊音, RMS)。
RMS 一定要在库里算好——选单元时要按响度对齐，渲染时再扫一遍 757 MB 太蠢。
"""
from __future__ import annotations

import json
import wave
from dataclasses import dataclass
from pathlib import Path

SR = 44100

# 清音（噪声/爆破/送气）。其余一律当浊音，走基频对齐。
UNVOICED = {"b", "p", "d", "t", "g", "k", "f", "h", "s", "sh", "x",
            "c", "ch", "q", "z", "zh", "j", "cl", "exh", "hx", "mlem"}


@dataclass
class Unit:
    phone: str
    wav: str            # 相对库根
    start: int          # 采样点
    end: int
    prev: str
    next: str
    rms: float
    f0: float = 0.0     # 浊音的中位基频；清音为 0

    @property
    def dur(self) -> int:
        return max(0, self.end - self.start)

    @property
    def dur_s(self) -> float:
        return self.dur / SR

    @property
    def voiced(self) -> bool:
        return self.phone not in UNVOICED


def period_samples(x, sr: int = SR, *, lo: float = 0.0014,
                   hi: float = 0.0180, thresh: float = 0.30):
    """自相关估周期（采样点）。估不出（清音/太短）返回 None。

    **必须取「第一个够高（≥ 0.9×最高峰）的延迟」，而不是全局最大**：
    周期信号在 2T、3T 处的自相关和 T 处几乎一样高，取全局最大会把 220 Hz
    认成 110 Hz——听感整整低一个八度。
    反过来，**不能加「必须是局部极大」的条件**：瓣宽只有一两个采样点时，
    噪声会让 T 处刚好不是严格极大，于是又跳回 2T（实测 440 Hz 被读成 220）。
    """
    import numpy as np

    n_lo, n_hi = max(2, int(sr * lo)), int(sr * hi)
    seg = np.asarray(x, dtype=np.float64)
    if len(seg) < 2 * n_hi:
        seg = np.pad(seg, (0, 2 * n_hi - len(seg)))
    seg = seg - seg.mean()
    n = 1 << int(np.ceil(np.log2(len(seg) + n_hi)))
    F = np.fft.rfft(seg, n)
    ac = np.fft.irfft(F * np.conj(F), n)[:n_hi + 2]
    if ac[0] <= 1e-12:
        return None
    ac = ac / ac[0]
    # 局部极大 = 候选周期。只看「够高（≥0.85×最高峰）」的那些，取**最短**的一个：
    # 短延迟可能是谐波周期（2T 只有 T 的一半），长延迟一定是倍周期。
    peaks = [j for j in range(n_lo + 1, n_hi)
             if ac[j] >= ac[j - 1] and ac[j] >= ac[j + 1]]
    if not peaks:
        return None
    top = max(ac[j] for j in peaks)
    if top < thresh:
        return None
    cand = [j for j in peaks if ac[j] >= 0.85 * top]
    k = min(cand)
    # 抛物线插值：T=100.2 这种非整数周期，整数峰会有几十音分误差
    if 0 < k < len(ac) - 1:
        a, b, c = ac[k - 1], ac[k], ac[k + 1]
        d = a - 2 * b + c
        if abs(d) > 1e-12:
            k = k + 0.5 * (a - c) / d
    return int(round(k))


def _read_lab(path: Path) -> list:
    """HTK lab → [(start_sample, end_sample, phone)]。"""
    out = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = line.split()
        if len(parts) < 3:
            continue
        try:
            a, b = int(parts[0]), int(parts[1])
        except ValueError:
            continue
        # 100ns → 采样点：t/1e7 秒 × 44100
        out.append((round(a * SR / 1e7), round(b * SR / 1e7), parts[2]))
    return out


def _scan(path: Path, spans: list) -> tuple:
    """一次读盘：返回每个 span 的 (RMS, f0)。f0 只在浊音段的中间 70% 上估。"""
    import numpy as np
    with wave.open(str(path), "rb") as w:
        if w.getsampwidth() != 2:
            raise ValueError(f"{path.name}: 只支持 16bit，实际 {w.getsampwidth()*8}bit")
        raw = w.readframes(w.getnframes())
    x = np.frombuffer(raw, dtype="<i2").astype(np.float64) / 32768.0
    rms, f0s = [], []
    for a, b, ph in spans:
        seg = x[max(0, a):min(len(x), b)]
        rms.append(float(np.sqrt(np.mean(seg * seg))) if len(seg) else 0.0)
        f0 = 0.0
        if ph not in UNVOICED and len(seg) > int(0.04 * SR):
            m = len(seg) // 2
            half = int(len(seg) * 0.35)
            T = period_samples(seg[m - half:m + half])
            if T:
                f0 = SR / T
        f0s.append(round(f0, 2))
    return rms, f0s


def build_index(root, out_json=None, *, progress=print) -> dict:
    """扫描库根（含 labs/ wavs/ 的目录）→ 索引 dict，并可选写 json。"""
    root = Path(root)
    labs, wavs = root / "labs", root / "wavs"
    if not labs.is_dir():
        raise FileNotFoundError(f"{labs} 不存在：root 应指向含 labs/ 与 wavs/ 的目录")
    phones: list = []
    files: list = []
    rows: list = []
    pi, fi = {}, {}

    def _pid(s):
        if s not in pi:
            pi[s] = len(phones)
            phones.append(s)
        return pi[s]

    def _fid(s):
        if s not in fi:
            fi[s] = len(files)
            files.append(s)
        return fi[s]

    lab_files = sorted(labs.glob("*.lab"))
    for n, lab in enumerate(lab_files, 1):
        segs = _read_lab(lab)
        if not segs:
            continue
        wav = wavs / (lab.stem + ".wav")
        if not wav.is_file():
            progress(f"跳过 {lab.stem}：缺 wav")
            continue
        try:
            rms, f0s = _scan(wav, segs)
        except Exception as e:                     # 坏文件不该整库崩
            progress(f"跳过 {lab.stem}：{e}")
            continue
        rel = f"wavs/{wav.name}"
        for k, (a, b, ph) in enumerate(segs):
            if b <= a:
                continue
            prev = segs[k - 1][2] if k else ""
            nxt = segs[k + 1][2] if k + 1 < len(segs) else ""
            rows.append([_pid(ph), _fid(rel), a, b, _pid(prev), _pid(nxt),
                         round(rms[k], 6), f0s[k]])
        if progress and n % 200 == 0:
            progress(f"  {n}/{len(lab_files)} 个分段…")

    idx = {"sr": SR, "root": str(root), "phones": phones, "files": files,
           "units": rows}
    if out_json:
        Path(out_json).write_text(json.dumps(idx, ensure_ascii=False),
                                  encoding="utf-8")
    return idx


class Bank:
    """索引的只读视图。"""

    def __init__(self, idx: dict):
        self.root = Path(idx["root"])
        self.sr = idx.get("sr", SR)
        self.phones = idx["phones"]
        self.files = idx["files"]
        self.units = [Unit(phone=self.phones[r[0]], wav=self.files[r[1]],
                           start=r[2], end=r[3], prev=self.phones[r[4]],
                           next=self.phones[r[5]], rms=r[6],
                           f0=(r[7] if len(r) > 7 else 0.0))
                      for r in idx["units"]]
        self.by_phone: dict = {}
        for u in self.units:
            self.by_phone.setdefault(u.phone, []).append(u)
        self._cache: dict = {}

    # ── 载入 ──
    @classmethod
    def load(cls, path) -> "Bank":
        return cls(json.loads(Path(path).read_text(encoding="utf-8")))

    def stats(self) -> dict:
        voiced = [u for u in self.units if u.voiced and u.f0 > 0]
        f0s = sorted(u.f0 for u in voiced)
        return {"分段": len(self.files), "单元": len(self.units),
                "音素种类": len(self.by_phone),
                "浊音单元": len(voiced),
                "F0 中位": round(f0s[len(f0s) // 2], 1) if f0s else 0,
                "F0 范围": (round(f0s[0], 1), round(f0s[-1], 1)) if f0s else (0, 0)}

    # ── 取样 ──
    def audio(self, unit: Unit):
        """取单元波形（float64，已按 RMS 之外的原样返回）。按文件缓存。"""
        import numpy as np
        x = self._cache.get(unit.wav)
        if x is None:
            if len(self._cache) > 24:              # 别把 757 MB 全吃进内存
                self._cache.clear()
            with wave.open(str(self.root / unit.wav), "rb") as w:
                raw = w.readframes(w.getnframes())
            x = np.frombuffer(raw, dtype="<i2").astype(np.float64) / 32768.0
            self._cache[unit.wav] = x
        return x[unit.start:unit.end]

    def choose(self, phone: str, *, prev: str = "", nxt: str = "",
               want_s: float = 0.12, f0: float = 0.0,
               need_voiced: bool | None = None,
               avoid: set | None = None) -> Unit | None:
        """挑单元：同音素 > 原生基频接近目标 > 前后文匹配 > 时长接近。

        **基频权重最高，因为它是音质的命门**：TD-PSOLA 不改共振峰，
        但改得越多（超过约 ±4 半音）越能听见「金属味 / 含糊」。
        宁可拿一个时长不合的单元去拉伸，也别拿音高差 8 个半音的硬搬。
        """
        cands = self.by_phone.get(phone)
        if not cands:
            # 兜底：韵尾类退到 a，其余宁可没有也别拿错音素
            if phone in ("N", "ng", "ii", "U", "ih", "i0"):
                cands = self.by_phone.get("a") or []
            if not cands:
                return None
        avoid = avoid or set()
        best, best_cost = None, 1e9
        import numpy as np
        for u in cands:
            if need_voiced is not None and u.voiced != need_voiced:
                continue
            if id(u) in avoid:
                continue
            cost = 0.0
            if u.voiced and f0 > 0:
                if u.f0 <= 0:                      # 估不出基频的浊音单元不敢用
                    cost += 1.5
                else:
                    cost += 0.9 * abs(12.0 * np.log2(u.f0 / f0)) / 12.0   # 半音/12
            cost += min(abs(u.dur_s - want_s), 0.35)                   # 秒
            if u.prev == prev:
                cost -= 0.030
            if u.next == nxt:
                cost -= 0.015
            if u.dur_s < 0.030:                                        # 太碎的单元拼接感重
                cost += 0.040
            if cost < best_cost:
                best, best_cost = u, cost
        return best
