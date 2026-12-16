# -*- coding: utf-8 -*-
"""规则锚点：从 54 个有标签样本生成确定性退化版本。

不是人耳标签；只用于给 critic 联合训练提供方向锚点。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "model", ROOT / "model" / "pipeline",
           ROOT / "analysis"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from features.dataset import load_labeled


def variants(x, y):
    x = np.asarray(x, dtype=np.float64).copy()
    out = [("base", x.copy(), float(y), "label")]
    # 更密、和弦更多
    d = x.copy()
    for i in [0, 10, 15, 16, 17, 18, 19, 27]:
        d[i] = d[i] * 1.35 + 0.05
    out.append(("dense", d, max(0.0, y - 0.08), "rule:dense"))
    # 更抖、更大跳、更宽
    j = x.copy()
    for i in [1, 4, 6, 7, 8, 9, 21]:
        j[i] = j[i] * 1.45 + 0.05
    out.append(("jagged", j, max(0.0, y - 0.12), "rule:jagged"))
    # 结构更平、对比更少
    f = x.copy()
    for i in [5, 7, 8, 9, 28, 29, 30, 31, 32]:
        f[i] = f[i] * 0.75
    out.append(("flat", f, max(0.0, y - 0.06), "rule:flat"))
    return out


def build(library):
    rows = load_labeled(library)
    out = []
    for r in rows:
        for kind, x, y, source in variants(r["x"], r["y"]):
            out.append({
                "key": f"{r['key']}::{kind}",
                "base": r["key"],
                "kind": kind,
                "source": source,
                "x": x.tolist(),
                "y": y,
            })
    return out


def main():
    library = ROOT.parent / "library"
    rows = build(library)
    out = library / "anchors" / "rule_anchors.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
                   encoding="utf-8")
    print(json.dumps({"anchors": len(rows), "out": str(out)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
