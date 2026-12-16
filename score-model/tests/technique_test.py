# -*- coding: utf-8 -*-
"""S02 局部技法特征 / 技法头 / 乐器族泛化基础。"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parent.parent
for _p in (ROOT, ROOT / "model", ROOT / "model" / "features",
           ROOT / "analysis", ROOT / "score", ROOT / "score" / "ms",
           ROOT / "score" / "ms" / "_core", ROOT / "score" / "perform"):
    if str(_p) not in _sys.path:
        _sys.path.insert(0, str(_p))

_sys.path.insert(0, str(ROOT / "model"))
import numpy as np
import model_v02 as mv
import s02_technique
from technique_head import TechniqueHead
from schema.instruments import profile, valid_technique

R = []
def check(name, cond, detail=""):
    R.append((name, bool(cond), detail))


def score():
    s = mv.ScoreV02(grid_units_per_quarter=480, time_beats=4, time_beat_type=4)
    s.instruments = [{"id": 1, "type": "acoustic_grand_piano"}]
    for i in range(16):
        s.notes.append(mv.NoteEvent(
            id=f"L{i:08d}", onset=i * 120, duration=90, voice="V1",
            staff="treble", measure=i // 16, pitch=mv.PitchSpell("C", 0, 4 + i // 8),
            dynamics_permille=700, release_state="given", instrument_id=1))
    return s

t = s02_technique.build(score())
check("T1 局部特征维度", t.shape == (len(s02_technique.FEATURE_NAMES),))
check("T2 局部特征有限", np.isfinite(t).all())
check("T3 键位跨度可计算", t[6] >= 0)
check("T4 钢琴高阶技法允许", valid_technique("acoustic_grand_piano", "octave")
      and valid_technique("acoustic_grand_piano", "tremolo"))
check("T5 乐器族", profile("electric_guitar_clean").family == "strings"
      and profile("kit_standard").family == "percussion")

X = np.random.default_rng(0).normal(size=(20, len(s02_technique.FEATURE_NAMES)))
Y = np.random.default_rng(1).integers(0, 2, size=(20, 3)).astype(float)
h = TechniqueHead(X.shape[1], ["a", "b", "c"]).fit(X, Y)
check("T6 技法头输出", h.predict_scores(X).shape == (20, 3))
check("T7 技法头预测", all(isinstance(x, list) for x in h.predict(X, threshold=0.5)))

fail = [r for r in R if not r[1]]
for name, ok_, detail in R:
    if not ok_:
        print(f"[FAIL] {name} {detail}")
print("=" * 52)
print(f"共 {len(R)} 项：通过 {len(R) - len(fail)}，失败 {len(fail)}")
raise SystemExit(0 if not fail else 1)
