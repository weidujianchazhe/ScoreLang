# -*- coding: utf-8 -*-
"""schema/版本/稳定词表/复合 manifest。"""
from __future__ import annotations

import json
import sys as _sys
import tempfile
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parent.parent
for _p in (ROOT, ROOT / "model", ROOT / "model" / "pipeline",
           ROOT / "model" / "schema"):
    if str(_p) not in _sys.path:
        _sys.path.insert(0, str(_p))

import tokenizer
import weights
from schema.instruments import allowed_techniques, valid_technique
from schema.manifest import ModelManifest
from schema.versions import FEATURE_VERSION, TOKENIZER_VERSION

R = []
def check(name, cond, detail=""):
    R.append((name, bool(cond), detail))


v = tokenizer.Vocab.build([["<bos>", "<p:C4>", "<eos>"]])
old_len = len(v)
old_p = v.stoi["<p:C4>"]
added = v.extend(["<tech:pizzicato>", "<inst_count:violin:5>"])
check("V1 词表只追加", len(v) == old_len + 2 and all(t in v.stoi for t in added))
check("V2 旧 ID 不变", v.stoi["<p:C4>"] == old_p)

with tempfile.TemporaryDirectory() as td:
    p = _Path(td) / "v.json"
    p.write_text(json.dumps({"version": "ms-token-1", "tokens": ["<pad>", "<bos>", "<eos>", "<unk>"]}), encoding="utf-8")
    old = tokenizer.Vocab.load(p)
    check("V3 兼容旧词表版本", old.stoi["<pad>"] == 0)

check("V4 技法白名单", valid_technique("violin", "pizzicato")
      and not valid_technique("piano", "pizzicato"))
check("V5 默认族", "pedal" in allowed_techniques("piano"))

with tempfile.TemporaryDirectory() as td:
    mp = _Path(td) / "manifest.json"
    m = ModelManifest.new(modules={"lm": "lm/perf_model.safetensors"},
                          feature_version=FEATURE_VERSION,
                          tokenizer_version=TOKENIZER_VERSION)
    m.save(mp)
    m2 = ModelManifest.load(mp)
    check("V6 manifest 版本", m2.data["tokenizer_version"] == TOKENIZER_VERSION)
    check("V7 manifest 路径检查", not m2.validate_paths(td)["ok"])

with tempfile.TemporaryDirectory() as td:
    wp = _Path(td) / "perf_model.safetensors"
    import numpy as np
    weights.save_weights(wp, {"x": np.zeros((2, 2), dtype=np.float32)},
                         {"model_type": "test", "tokenizer_version": TOKENIZER_VERSION,
                          "vocab_size": 10})
    check("V8 兼容性检查", weights.validate_compatibility(
        wp, {"tokenizer_version": TOKENIZER_VERSION, "vocab_size": 10})["ok"])

fail = [r for r in R if not r[1]]
for name, ok_, detail in R:
    if not ok_:
        print(f"[FAIL] {name} {detail}")
print("=" * 52)
print(f"共 {len(R)} 项：通过 {len(R) - len(fail)}，失败 {len(fail)}")
raise SystemExit(0 if not fail else 1)
