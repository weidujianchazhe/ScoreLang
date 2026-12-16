# -*- coding: utf-8 -*-
"""S02 辅助目标 / 辅助头 / adapter。"""
from __future__ import annotations

import sys as _sys
import tempfile
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parent.parent
for _p in (ROOT, ROOT / "model", ROOT / "model" / "pipeline",
           ROOT / "analysis", ROOT / "analyze"):
    if str(_p) not in _sys.path:
        _sys.path.insert(0, str(_p))

import numpy as np
import model_v02 as mv
import s02_targets
from s02_head import S02Adapter, S02AuxHead
import weights

R = []
def check(name, cond, detail=""):
    R.append((name, bool(cond), detail))


def score():
    s = mv.ScoreV02(grid_units_per_quarter=480, time_beats=4, time_beat_type=4)
    s.instruments = [{"id": 1, "type": "piano", "subtype": None, "section": "keyboard"}]
    for i in range(8):
        s.notes.append(mv.NoteEvent(
            id=f"L{i:08d}", onset=i * 480, duration=480, voice="RH",
            staff="treble", measure=i // 4,
            pitch=mv.PitchSpell("CDEFGABC"[i], 0, 4),
            dynamics_permille=700, release_state="given", instrument_id=1))
    return s


t = s02_targets.build_targets(score())
check("A1 目标维度", t.shape == (len(s02_targets.TARGET_NAMES),))
check("A2 目标有限", np.isfinite(t).all())
check("A3 目标命名", len(s02_targets.TARGET_NAMES) == len(set(s02_targets.TARGET_NAMES)))

X = np.random.default_rng(0).normal(size=(30, 12))
Y = np.random.default_rng(1).normal(size=(30, t.shape[0]))
h = S02AuxHead(12, t.shape[0]).fit(X, Y)
check("A4 辅助头输出", h.predict(X).shape == (30, t.shape[0]))
check("A5 辅助头拟合", np.mean((h.predict(X) - Y) ** 2) < 1.0)

ad = S02Adapter(t.shape[0], 8).fit(np.vstack([t, t + 0.1]))
check("A6 adapter 输出", ad.transform(np.vstack([t])).shape == (1, 8))
check("A7 adapter 有限", np.isfinite(ad.transform(np.vstack([t]))).all())

with tempfile.TemporaryDirectory() as td:
    p = _Path(td) / "head.safetensors"
    weights.save_weights(p, h.state_dict(), {"model_type": "s02_head"})
    check("A8 辅助头可保存", weights.validate_weights(p)["ok"])

fail = [r for r in R if not r[1]]
for name, ok_, detail in R:
    if not ok_:
        print(f"[FAIL] {name} {detail}")
print("=" * 52)
print(f"共 {len(R)} 项：通过 {len(R) - len(fail)}，失败 {len(fail)}")
raise SystemExit(0 if not fail else 1)
