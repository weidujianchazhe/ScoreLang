# -*- coding: utf-8 -*-
"""生成后约束：先过 MS 校验，再允许渲染。"""
from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
for _p in (_ROOT, _ROOT / "model", _ROOT / "analysis",
           _ROOT / "score", _ROOT / "score" / "ms",
           _ROOT / "score" / "ms" / "_core", _ROOT / "score" / "perform"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import tokenizer


def check_tokens(tokens, *, time_base_us: int = 500_000) -> dict:
    try:
        score = tokenizer.to_score(tokens)
    except Exception as e:
        return {"ok": False, "errors": [f"token→score: {e}"], "notes": 0}
    if not score.notes:
        return {"ok": False, "errors": ["没有音符"], "notes": 0}
    try:
        import s02_to_ms
        doc, gaps = s02_to_ms.from_s02(score, time_base_us=time_base_us)
        errors = []
        if gaps:
            errors = [f"{g.get('code')}: {g.get('detail')}" for g in gaps]
        return {"ok": not errors, "errors": errors, "notes": len(score.notes),
                "gaps": gaps}
    except Exception as e:
        return {"ok": False, "errors": [str(e)], "notes": len(score.notes)}


def filter_tokens(candidates, **kwargs):
    good, rejected = [], []
    for t in candidates:
        r = check_tokens(t, **kwargs)
        (good if r["ok"] else rejected).append((t, r))
    return good, rejected
