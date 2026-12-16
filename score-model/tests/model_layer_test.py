# -*- coding: utf-8 -*-
"""model 层：词表 / 权重格式 / 最小训练闭环。"""
from __future__ import annotations

import sys as _sys
import tempfile
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parent.parent
for _p in (ROOT, ROOT / "score", ROOT / "score" / "ms",
           ROOT / "score" / "ms" / "_core", ROOT / "score" / "perform",
           ROOT / "score" / "render", ROOT / "score" / "audio",
           ROOT / "score" / "importers", ROOT / "score" / "tools",
           ROOT / "analysis", ROOT / "model", ROOT / "score" / "scripts"):
    if str(_p) not in _sys.path:
        _sys.path.insert(0, str(_p))

import model_v02 as mv
import tokenizer
import train
import weights

R = []
def check(name, cond, detail=""):
    R.append((name, bool(cond), detail))


def score_with(notes):
    s = mv.ScoreV02(grid_units_per_quarter=480, time_beats=4, time_beat_type=4)
    s.instruments = [{"id": 1, "type": "piano", "subtype": None, "section": "keyboard"}]
    s.notes = notes
    return s


def n(i, onset, dur, step, alter, octave, voice="RH"):
    return mv.NoteEvent(
        id=f"L{i:08d}", onset=onset, duration=dur, voice=voice,
        staff="treble", measure=onset // 1920,
        pitch=mv.PitchSpell(step, alter, octave),
        dynamics_permille=700, release_state="given", instrument_id=1)


s1 = score_with([n(1, 0, 480, "C", 0, 4), n(2, 480, 480, "E", 0, 4),
                 n(3, 960, 480, "G", 0, 4), n(4, 1440, 480, "C", 0, 5)])
s2 = score_with([n(1, 0, 480, "C", 0, 4), n(2, 480, 480, "D", 0, 4),
                 n(3, 960, 480, "E", 0, 4), n(4, 1440, 480, "G", 0, 4)])

toks = tokenizer.tokenize(s1)
check("M1 词表含 BOS/EOS", toks[0] == "<bos>" and toks[-1] == "<eos>")
check("M2 音高拼写保留", "<p:C4>" in toks and "<p:C5>" in toks)
check("M3 小节/时间/时值", "<bar:0>" in toks and "<t:0>" in toks and "<dur:480>" in toks)
check("M4 事件还原", len(tokenizer.decode_events(toks)) == 4
      and tokenizer.decode_events(toks)[0]["pitch"] == "C4")

v = tokenizer.Vocab.build([toks, tokenizer.tokenize(s2)])
ids = v.encode(toks)
check("M5 词表可编码", len(ids) == len(toks) and all(isinstance(i, int) for i in ids))
check("M6 特殊 token", v.pad_id == 0 and v.unk_id == 3)

with tempfile.TemporaryDirectory() as td:
    vp = _Path(td) / "vocab.json"
    v.save(vp)
    v2 = tokenizer.Vocab.load(vp)
    check("M7 词表保存/加载", v2.itos == v.itos)

    rep = train.train_bigram([s1, s2], _Path(td))
    check("M8 训练产出权重", _Path(rep["weights"]).exists())
    tensors, cfg = weights.load_weights(rep["weights"])
    check("M9 权重格式/张量", cfg["format"] == weights.WEIGHT_FORMAT
          and "bigram.logits" in tensors and cfg["model_type"] == "token_bigram")
    check("M10 权重校验", weights.validate_weights(rep["weights"])["ok"])
    dist = train.next_token_distribution(rep["weights"], "<bos>")
    check("M11 可做下一 token 查询", len(dist) > 0)

fail = [r for r in R if not r[1]]
for name, ok_, detail in R:
    if not ok_:
        print(f"[FAIL] {name} {detail}")
print("=" * 52)
print(f"共 {len(R)} 项：通过 {len(R) - len(fail)}，失败 {len(fail)}")
raise SystemExit(0 if not fail else 1)
