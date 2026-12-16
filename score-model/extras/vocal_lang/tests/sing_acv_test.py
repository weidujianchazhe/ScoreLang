# -*- coding: utf-8 -*-
"""ACV 采样拼接后端测试：建库 / 选单元 / PSOLA 音高 / 段级语义兑现。

不依赖 424 MB 的真实数据集：这里现场合成一个「迷你 ACV 库」（4 个 wav + .lab），
格式与官方完全一致（16bit 44.1k 单声道 + HTK 100ns 标注），所以能测到真路径。

跑法：
    python tests/sing_acv_test.py
"""
from __future__ import annotations

import sys as _sys
import tempfile
import wave
from pathlib import Path as _Path

import numpy as np

ROOT = _Path(__file__).resolve().parent.parent
for _p in (ROOT, ROOT / "score" / "audio", ROOT / "score" / "ms", ROOT / "ms/_core",
           ROOT / "score" / "perform", ROOT / "score" / "render", ROOT / "analysis"):
    if str(_p) not in _sys.path:
        _sys.path.insert(0, str(_p))

import acv_bank
import ms_author as au
import sing_acv as sa
import sing_score as ss

R = []
SR = 44100


def check(name, cond, detail=""):
    R.append((name, bool(cond), detail))


def _write_wav(path, x, sr=SR):
    y = np.clip(x, -1.0, 1.0)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((y * 32767).astype("<i2").tobytes())


def _tone(f, dur, sr=SR, nh=8, amp=0.3):
    t = np.arange(int(dur * sr)) / sr
    return amp * sum(np.sin(2 * np.pi * f * h * t) / h for h in range(1, nh + 1))


def _noise(dur, sr=SR, amp=0.2, seed=0):
    return amp * np.random.default_rng(seed).standard_normal(int(dur * sr))


def _cents(f, ref):
    return 1200 * np.log2(f / ref) if f > 0 else -9999


def _f0(x, sr=SR):
    T = acv_bank.period_samples(x, sr)
    return sr / T if T else 0.0


def build_mini(root: _Path):
    """迷你库：a@200 / a@400 / sh（清音）/ ng@200 + ACV 的合成韵母 iA / A / N。

    **iA / A / N 必须单独建**：ACV 是「介音+韵腹合成一个音素、韵尾独立」，
    `shan`→`sh a N`、`xiang`→`x iA ng`。只建 a/sh/ng 会让整音节选不到单元。
    """
    (root / "labs").mkdir(parents=True)
    (root / "wavs").mkdir(parents=True)
    items = [("001", "a", _tone(200, 0.30), 0.30),
             ("002", "a", _tone(400, 0.30), 0.30),
             ("003", "sh", _noise(0.15), 0.15),
             ("004", "ng", _tone(200, 0.20), 0.20),
             ("005", "iA", _tone(200, 0.32), 0.32),
             ("006", "A", _tone(200, 0.26), 0.26),
             ("007", "N", _tone(200, 0.17), 0.17)]
    for name, ph, sig, dur in items:
        _write_wav(root / "wavs" / f"{name}.wav", sig)
        us = int(round(dur * 1e7))            # 100ns 单位
        (root / "labs" / f"{name}.lab").write_text(f"0 {us} {ph}\n", encoding="utf-8")


tmp = _Path(tempfile.mkdtemp(prefix="acvbank_"))
build_mini(tmp)

# ── 建库 ──
idx = acv_bank.build_index(tmp, progress=None)
bank = acv_bank.Bank(idx)
check("B01 索引单元数与 lab 行数一致", len(bank.units) == 7, str(len(bank.units)))
check("B02 索引记住文件与音素", bank.units[0].wav == "wavs/001.wav"
      and "a" in bank.by_phone and "sh" in bank.by_phone,
      str(sorted(bank.by_phone)))

f0_a200 = bank.by_phone["a"][0].f0
f0_a400 = bank.by_phone["a"][1].f0
check("B03 浊音单元估出基频（±20 音分）",
      abs(_cents(f0_a200, 200)) < 20 and abs(_cents(f0_a400, 400)) < 20,
      f"{f0_a200:.1f} / {f0_a400:.1f}")
check("B04 清音单元基频为 0", bank.by_phone["sh"][0].f0 == 0,
      str(bank.by_phone["sh"][0].f0))
check("B05 清音判定不吃掉鼻音", (not bank.by_phone["sh"][0].voiced)
      and bank.by_phone["ng"][0].voiced)

# ── 选单元 ──
near400 = bank.choose("a", f0=400, want_s=0.25)
near200 = bank.choose("a", f0=200, want_s=0.25)
check("B06 按目标基频选单元", near400.f0 > near200.f0,
      f"{near400.f0:.0f} vs {near200.f0:.0f}")
check("B07 不选比目标短的离谱单元", bank.choose("a", f0=400, want_s=0.9).dur_s >= 0.2,
      str(bank.choose("a", f0=400, want_s=0.9).dur_s))
check("B08 库里没有的音素返回 None", bank.choose("zh", want_s=0.1) is None)
check("B09 韵尾缺音素时兜底到 a", bank.choose("N", want_s=0.1) is not None)

# ── PSOLA：音高必须对，长度必须准 ──
src = _tone(200, 0.40)
for name, tgt, tol in (("C01 目标 200 Hz 保持", 200.0, 25),
                       ("C02 目标 330 Hz 升高", 330.0, 25),
                       ("C03 目标 494 Hz 大幅升高", 494.0, 35),
                       ("C04 目标 150 Hz 降低", 150.0, 25)):
    L = int(0.30 * SR)
    y = sa._psola(src, SR, np.full(L, tgt), L)
    got = _f0(y[int(0.1 * L):int(0.1 * L) + 6000])
    check(name, abs(_cents(got, tgt)) < tol, f"实得 {got:.0f} Hz / 目标 {tgt:.0f}")
    check(name.replace("C0", "C1", 1) + "（长度精确）", len(y) == L, f"{len(y)} vs {L}")

y = sa._psola(src, SR, np.full(int(0.2 * SR), 300.0), int(0.2 * SR))
check("C09 无 NaN / 无溢出", np.all(np.isfinite(y)) and np.abs(y).max() < 4.0,
      f"max {np.abs(y).max():.2f}")
check("C10 清音走 OLA，长度精确", len(sa._ola(_noise(0.15), int(0.30 * SR))) == int(0.30 * SR))

# ── 整段渲染：段级语义落到样本上 ──
used, evs, segs = set(), [], []
e, s = au.write_vocal(units=[("initial", "sh", 1), ("medial", "i", 1),
                             ("nucleus", "a", 1), ("coda", "ng", 1)],
                      onset_us=0, duration_us=900_000, semitone=60,
                      used_ids=used)
evs += e
segs += s
doc = au.to_document(evs, instruments=[au.make_instrument("P1", "soprano")], segments=segs)
sch = ss.build_schedule(doc)
sch.notes[0].phones[0].voiced = False          # sh 是清音（作者接口不查发音表）
sch.notes[0].phones[0].manner = "fricative"

wav = sa.render(sch, bank, sr=SR, tail_s=0.1)
check("D01 渲染长度 = 曲长 + 尾巴", abs(len(wav) / SR - (0.9 + 0.1)) < 0.02,
      f"{len(wav)/SR:.3f}s")
check("D02 输出为有限值且峰值 0.9", np.all(np.isfinite(wav))
      and abs(float(np.abs(wav).max()) - 0.9) < 0.02, f"{np.abs(wav).max():.3f}")

note = sch.notes[0]
T = int(round(SR / (440 * 2 ** ((note.semitone - 69) / 12))))


def _ac(seg, T):
    seg = np.asarray(seg, dtype=float)
    seg = seg - seg.mean()
    if len(seg) < 2 * T:
        return 0.0
    n = 1 << int(np.ceil(np.log2(len(seg) + T)))
    F = np.fft.rfft(seg, n)
    a = np.fft.irfft(F * np.conj(F), n)[:T + 2]
    return float(a[T] / a[0]) if a[0] else 0.0


def _win(phone):
    a = int(phone.start_us / 1e6 * SR)
    b = int(phone.end_us / 1e6 * SR)
    return wav[a:b]


p_init, p_nucl, p_coda = note.phones[0], note.phones[2], note.phones[3]
check("D03 清音段无周期性", _ac(_win(p_init), T) < 0.5, f"{_ac(_win(p_init), T):.2f}")
check("D04 韵腹段强周期性", _ac(_win(p_nucl), T) > 0.6, f"{_ac(_win(p_nucl), T):.2f}")
check("D05 韵尾在自己的时间窗里发声（不是静音）",
      float(np.abs(_win(p_coda)).max()) > 0.02
      and _ac(_win(p_coda), T) > 0.5,
      f"峰值 {np.abs(_win(p_coda)).max():.3f} / 周期性 {_ac(_win(p_coda), T):.2f}")
check("D06 段外（音尾之后）是静音", float(np.abs(wav[int(0.95 * SR):int(0.98 * SR)]).max()) < 0.02,
      f"{np.abs(wav[int(0.95*SR):int(0.98*SR)]).max():.3f}")

fails = [r for r in R if not r[1]]
print("=" * 52)
for name, ok, detail in R:
    print(f"{'✓' if ok else '✗'} {name}" + (f"   [{detail}]" if detail and not ok else ""))
print("=" * 52)
print(f"共 {len(R)} 项：通过 {len(R)-len(fails)}，失败 {len(fails)}")
_sys.exit(1 if fails else 0)
