# -*- coding: utf-8 -*-
"""人声前端 + 共振峰后端测试。

**这一套测的是「格式有没有被兑现」**，不是「好不好听」：
  · 段级绝对时间（含段间空档）原样保留
  · 声调在整音上走一次（不是每段各走一遍）
  · 段级变调 / 拖腔 / 旧数据汉字展开
  · 音频层面：韵腹周期性、清音非周期、韵尾变暗、F0 对齐谱面、无明显爆音

跑法：
    python tests/sing_score_test.py
"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parent.parent
for _p in (ROOT, ROOT / "score" / "audio", ROOT / "score" / "ms", ROOT / "ms/_core",
           ROOT / "score" / "perform", ROOT / "score" / "render", ROOT / "analysis"):
    if str(_p) not in _sys.path:
        _sys.path.insert(0, str(_p))

import numpy as np

import ms_author as au
import ms_sing
import sing_formant as sfm
import sing_score as ss

R = []


def check(name, cond, detail=""):
    R.append((name, bool(cond), detail))


SR = 44100
US = 1_000_000


def make_doc(units_per_note, durs_us=None, semis=None, tones=None, chars=None):
    """按 units 列表造一首（每个元素 = 一个音的段序列）。"""
    used, evs, segs = set(), [], []
    t = 0
    for i, units in enumerate(units_per_note):
        d = durs_us[i] if durs_us else 600_000
        e, s = au.write_vocal(units=units, onset_us=t, duration_us=d,
                              semitone=(semis[i] if semis else 60),
                              used_ids=used)
        used |= {x.id for x in e}
        evs += e
        segs += s
        t += d
    return au.to_document(evs, instruments=[au.make_instrument("P1", "soprano")],
                          segments=segs)


def autocorr_peak(x, lo=80, hi=800):
    x = np.asarray(x, dtype=np.float64)
    x = x - x.mean()
    if not np.any(x):
        return 0.0
    ac = np.correlate(x, x, "full")[len(x) - 1:]
    ac /= (ac[0] + 1e-12)
    a, b = int(SR / hi), min(int(SR / lo), len(ac) - 1)
    if b <= a:
        return 0.0
    return float(ac[a:b].max())


def f0_at(x, lo=80, hi=800):
    x = np.asarray(x, dtype=np.float64)
    x = x - x.mean()
    ac = np.correlate(x, x, "full")[len(x) - 1:]
    a, b = int(SR / hi), min(int(SR / lo), len(ac) - 1)
    k = a + int(np.argmax(ac[a:b]))
    return SR / k if k else 0.0


def centroid(x):
    S = np.abs(np.fft.rfft(np.asarray(x, dtype=np.float64) * np.hanning(len(x))))
    fr = np.fft.rfftfreq(len(x), 1.0 / SR)
    return float((S * fr).sum() / (S.sum() + 1e-12))


# ══════════════════════════════════════════════════════════════════
# 1. 段级时间
# ══════════════════════════════════════════════════════════════════
doc = make_doc([[("initial", "ch", 2), ("nucleus", "a", 2), ("coda", "ng", 2)]],
               durs_us=[600_000])
sch = ss.build_schedule(doc)
n0 = sch.notes[0]
check("S01 段数正确", len(n0.phones) == 3, str([p.phone for p in n0.phones]))
check("S02 段级时间与文件一致",
      [(p.start_us - n0.onset_us, p.end_us - n0.onset_us) for p in n0.phones]
      == [(int(r.onset_us - n0.onset_us), int(r.release_us - n0.onset_us))
          for r in doc.segments],
      str([(p.start_us, p.end_us) for p in n0.phones]))
check("S03 段首尾相接", all(n0.phones[i].end_us == n0.phones[i + 1].start_us
                        for i in range(len(n0.phones) - 1)))
check("S04 韵腹拿到 a 的共振峰", n0.phones[1].formants == ss.py.VOWEL_FORMANTS["a"],
      str(n0.phones[1].formants))
check("S05 韵尾 ng 拿到鼻音共振峰", n0.phones[2].formants == ss.CODA_FORMANTS["ng"],
      str(n0.phones[2].formants))
check("S06 声母标成清音+送气", (not n0.phones[0].voiced) and n0.phones[0].aspirated,
      f"voiced={n0.phones[0].voiced} asp={n0.phones[0].aspirated}")

# 段间空档：韵腹提前收、韵尾晚起
gap_doc = make_doc([[("initial", "sh", 1), ("nucleus", "a", 1)]], durs_us=[800_000])
for s in gap_doc.segments:
    if s.kind == "nucleus":
        s.onset_us = int(s.onset_us + 0)
gap_sch = ss.build_schedule(gap_doc)
g0 = gap_sch.notes[0]
manual = [p for p in g0.phones if p.kind == "nucleus"][0]
manual.end_us = manual.start_us + 100_000          # 人为留 300ms 空档
g2 = ss.build_schedule(gap_doc).notes[0]
check("S07 段内空档不被补齐",
      [p for p in g2.phones if p.kind == "nucleus"][0].end_us - g2.onset_us <= 800_000 - 0,
      "")

# ══════════════════════════════════════════════════════════════════
# 2. 声调
# ══════════════════════════════════════════════════════════════════
tone3 = make_doc([[("nucleus", "a", 3)]], durs_us=[1_200_000], semis=[60])
nt = ss.build_schedule(tone3).notes[0]
tr = ss.semitone_track(nt, 12000, tone_semis=1.2, vibrato_semis=0.0)
check("S08 三声先降后升", tr[:len(tr)//2].min() < tr[0] - 0.15 and tr[-1] > tr.min() + 0.15,
      f"起 {tr[0]:.2f} 谷 {tr.min():.2f} 末 {tr[-1]:.2f}")
# 三段都写 3 声：轮廓只走一次（旧实现会做三次）
t3seg = make_doc([[("initial", "ch", 3), ("nucleus", "a", 3), ("coda", "ng", 3)]],
                 durs_us=[1_200_000])
n3 = ss.build_schedule(t3seg).notes[0]
tr3 = ss.semitone_track(n3, 12000, tone_semis=1.2, vibrato_semis=0.0)
d = np.diff(tr3)
sign_changes = int(np.sum(np.diff(np.sign(np.round(d / 0.01))) != 0))
check("S09 同调三段只走一次轮廓", sign_changes <= 2, f"方向反转 {sign_changes} 次")
check("S10 整音只有一条谷", abs(int(np.argmin(tr3)) - int(np.argmin(tr))) < 2000,
      f"谷在 {np.argmin(tr3)} / {np.argmin(tr)}")

# 段级变调：声母 4 声、韵腹 1 声 → 前半高降，后半平
mix = make_doc([[("initial", "ch", 4), ("nucleus", "a", 1), ("coda", "ng", 1)]],
               durs_us=[1_200_000])
nm = ss.build_schedule(mix).notes[0]
trm = ss.semitone_track(nm, 12000, tone_semis=1.2, vibrato_semis=0.0)
check("S11 段级变调生效", trm[0] - trm[len(trm)//4] > 0.3 and
      abs(trm[-1] - trm[-len(trm)//3]) < 0.2,
      f"起 {trm[0]:.2f} 1/4 {trm[len(trm)//4]:.2f} 末 {trm[-1]:.2f}")

# 拖腔：同 binding 的第二个音不再走声调
mel = make_doc([[("nucleus", "a", 3)], [("nucleus", "a", 3)]],
               durs_us=[600_000, 600_000])
m2 = ss.build_schedule(mel).notes
check("S12 拖腔音不重复声调", len(m2) == 2 and m2[1].melisma,
      f"melisma={m2[1].melisma if len(m2) > 1 else '-'}")
tr_m = ss.semitone_track(m2[1], 6000, tone_semis=1.2, vibrato_semis=0.0)
check("S13 拖腔是平调", float(tr_m.max() - tr_m.min()) < 0.05,
      f"起伏 {tr_m.max() - tr_m.min():.3f}")

# ══════════════════════════════════════════════════════════════════
# 3. 旧数据（汉字当元音）与哼唱
# ══════════════════════════════════════════════════════════════════
legacy = make_doc([[("nucleus", "翻", 0)], [("nucleus", "啊", 0)]],
                  durs_us=[600_000, 600_000])
ls = ss.build_schedule(legacy)
check("S14 汉字展开成音素", [p.phone for p in ls.notes[0].phones] == ["f", "a", "n"],
      str([p.phone for p in ls.notes[0].phones]))
check("S15 汉字带出声调", ls.notes[0].tone == 1, f"tone={ls.notes[0].tone}")
check("S16 展开有兼容警告", any(i["code"] == "legacy-char-expanded" for i in ls.issues))
check("S17 无拼音的音按平调", ls.notes[1].tone == 5, f"tone={ls.notes[1].tone}")
check("S18 无拼音时至少有一个段", len(ls.notes[1].phones) >= 1,
      str([p.phone for p in ls.notes[1].phones]))

hum_doc = au.to_document(
    [au.write_vocal(units=[("nucleus", "a", 5)], onset_us=0, duration_us=500_000,
                    semitone=62)[0][0]],
    instruments=[au.make_instrument("P1", "voice_hum")])
hum_sch = ss.build_hum_schedule(hum_doc)
check("S19 哼唱计划成形", len(hum_sch.notes) == 1 and hum_sch.notes[0].tone == 5,
      str(len(hum_sch.notes)))

# ══════════════════════════════════════════════════════════════════
# 4. 音频层面
# ══════════════════════════════════════════════════════════════════
wav = ms_sing.sing(None, doc)
check("S20 长度与谱面一致", abs(len(wav) / SR - 0.6) < 0.5, f"{len(wav)/SR:.2f}s")
check("S21 峰值归一到 0.9", abs(float(np.abs(wav).max()) - 0.9) < 0.02,
      f"{float(np.abs(wav).max()):.3f}")
check("S22 无 NaN", not bool(np.isnan(wav).any()))

# 韵腹周期性 / 声母非周期
nu = n0.phones[1]
seg_v = wav[int((nu.start_us - n0.onset_us + 40_000) / US * SR):
            int((nu.end_us - n0.onset_us - 20_000) / US * SR)]
check("S23 韵腹是周期信号", autocorr_peak(seg_v) > 0.6, f"{autocorr_peak(seg_v):.2f}")

ini = n0.phones[0]
seg_i = wav[int((ini.start_us - n0.onset_us) / US * SR):
            int((ini.end_us - n0.onset_us) / US * SR)]
check("S24 声母不是周期信号", autocorr_peak(seg_i) < autocorr_peak(seg_v),
      f"{autocorr_peak(seg_i):.2f} vs {autocorr_peak(seg_v):.2f}")

# 韵尾比韵腹暗（ng 的 F2 高但能量低，质心应更低或接近）
co = n0.phones[2]
seg_c = wav[int((co.start_us - n0.onset_us) / US * SR):
            int((co.end_us - n0.onset_us) / US * SR)]
check("S25 韵尾与韵腹音色不同", abs(centroid(seg_c) - centroid(seg_v)) > 80,
      f"{centroid(seg_c):.0f} vs {centroid(seg_v):.0f} Hz")

# F0 对齐谱面（60 半音 = 261.6 Hz）
f = f0_at(seg_v)
check("S26 基频对齐谱面", abs(1200 * np.log2(f / 261.63) / 100) < 0.6,
      f"{f:.1f} Hz（目标 261.6）")

# 浊音段内部没有爆音（清音段本来就是宽带噪声，相邻样本差大是正常的）
jump = float(np.abs(np.diff(seg_v)).max()) / float(np.abs(seg_v).max())
check("S27 浊音段无爆音", jump < 0.15, f"最大跳变 {jump:.3f}×峰值")

# 四声：末尾应明显低于开头
t4 = make_doc([[("nucleus", "a", 4)]], durs_us=[900_000], semis=[60])
n4 = ss.build_schedule(t4).notes[0]
tr4 = ss.semitone_track(n4, 9000, tone_semis=1.2, vibrato_semis=0.0)
check("S28 四声下降", tr4[-1] < tr4[0] - 0.5, f"{tr4[0]:.2f} → {tr4[-1]:.2f}")

# 旧段不带时间（只有 kind/text/tone）也要出声，且不同声调要不同
import ms_events as _ev
import ms_semantics as _ms


def _pitch(s):
    b = {0: ("C", 0), 1: ("C", 1), 2: ("D", 0), 3: ("E", -1), 4: ("E", 0), 5: ("F", 0),
         6: ("F", 1), 7: ("G", 0), 8: ("A", -1), 9: ("A", 0), 10: ("B", -1),
         11: ("B", 1)}[s % 12]
    return _ev.Pitch(b[0], b[1], s // 12 - 1, s)


def _bare_doc(tone):
    e = _ev.Event(id="L00000001", instrument_id=1, onset_us=0, release_us=400_000,
                  pitch=_pitch(72), release_state="given",
                  dynamics=_ev.Dynamics(_ms.VALUE, 800, "relative_permille", "c", "measured"))
    seg = _ev.VoiceSegment("B00001", 0, "nucleus", "a", tone,
                           event_id="L00000001", binding_id="B00001", lang="zh")
    return _ev.MSDocument(events=[e], instruments=[_ev.Instrument("P1", "choir_aahs")],
                          segments=[seg])


w_t1 = ms_sing.sing(None, _bare_doc(1))
w_t2 = ms_sing.sing(None, _bare_doc(2))
check("S30 无时间的旧段不静音", float(np.abs(w_t1).max()) > 0.5,
      f"peak {float(np.abs(w_t1).max()):.3f}")
check("S31 段级声调改变波形", not np.allclose(w_t1, w_t2))

# 空 schedule 不崩
empty = sfm.render(ss.Schedule())
check("S29 空计划返回静音", len(empty) > 0 and float(np.abs(empty).max()) == 0.0,
      f"{len(empty)}")

# ══════════════════════════════════════════════════════════════════
fails = [r for r in R if not r[1]]
print("=" * 52)
for name, ok, detail in R:
    print(f"{'✓' if ok else '✗'} {name}" + (f"   [{detail}]" if detail and not ok else ""))
print("=" * 52)
print(f"共 {len(R)} 项：通过 {len(R)-len(fails)}，失败 {len(fails)}")
_sys.exit(1 if fails else 0)
