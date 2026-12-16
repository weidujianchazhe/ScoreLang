# -*- coding: utf-8 -*-
"""B 生成合法性评估：采样若干段，测 token/ScoreV02/MS。"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
for _p in (_ROOT, _ROOT / "model", _ROOT / "analysis",
           _ROOT / "score", _ROOT / "score" / "ms",
           _ROOT / "score" / "ms" / "_core", _ROOT / "score" / "perform"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from agent.constraints import check_tokens
from agent.lm_generator import LMGenerator
import tokenizer


PROMPTS = [
    ["<bos>", "<task:compose>", "<bars:4>", "<style:classical:1.00>",
     "<inst_type:piano>", "<bpm:90>", "<meter:4/4>"],
    ["<bos>", "<grid:480>", "<meter:4/4>", "<inst:1:piano:->", "<bar:1>"],
]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--checkpoint", required=True)
    ap.add_argument("--vocab", default=None)
    ap.add_argument("--n", type=int, default=3)
    ap.add_argument("--max-new", type=int, default=96)
    args = ap.parse_args(argv)
    cp = Path(args.checkpoint)
    vocab = args.vocab or str(cp.with_name("vocab.json"))
    g = LMGenerator.from_checkpoint(cp, vocab)
    rows = []
    for i in range(args.n):
        prompt = PROMPTS[i % len(PROMPTS)]
        out = g.generate(prompt, max_new_tokens=args.max_new, temperature=0.8, top_k=10)
        unk = out.count("<unk>")
        valid = check_tokens(out)
        rows.append({"i": i, "unk": unk, "valid": bool(valid["ok"]),
                     "notes": valid.get("notes", 0), "errors": valid.get("errors", [])[:2],
                     "tokens": len(out)})
    print(json.dumps({"checkpoint": str(cp), "rows": rows,
                      "valid_rate": sum(r["valid"] for r in rows) / max(1, len(rows))},
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
