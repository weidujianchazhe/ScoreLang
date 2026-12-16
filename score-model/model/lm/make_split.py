# -*- coding: utf-8 -*-
"""从 curation_manifest 生成 B 预训练的 train/valid/test 切分。"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path


def hkey(row, seed):
    return hashlib.sha256(f"{seed}:{row['run_id']}".encode()).hexdigest()


def quotas(groups, targets):
    """最大余数法按组分配目标数量。"""
    total = sum(len(v) for v in groups.values())
    out = {}
    allocated = {k: 0 for k in targets}
    remainders = []
    for name, target in targets.items():
        for g, rows in groups.items():
            exact = len(rows) * target / total
            base = int(exact)
            out[(name, g)] = base
            allocated[name] += base
            remainders.append((exact - base, name, g))
    for name, target in targets.items():
        left = target - allocated[name]
        for _, n, g in sorted(remainders, reverse=True):
            if left <= 0:
                break
            if n != name:
                continue
            # 不把一组分空
            if out[(name, g)] + 1 < len(groups[g]):
                out[(name, g)] += 1
                left -= 1
    return out


def main(manifest_path, out_path, *, seed=11):
    rows = [json.loads(x) for x in Path(manifest_path).read_text(encoding="utf-8").splitlines()
            if x.strip()]
    rows = [r for r in rows if r.get("status") == "pass" and r.get("normalized")]
    groups = {}
    for r in rows:
        groups.setdefault(r.get("batch", "unknown"), []).append(r)
    for g in groups:
        groups[g].sort(key=lambda r: hkey(r, seed))

    q = quotas(groups, {"valid": 50, "test": 75})
    split = {"train": [], "valid": [], "test": []}
    for g, rs in groups.items():
        nv = q[("valid", g)]
        nt = q[("test", g)]
        split["valid"].extend(rs[:nv])
        split["test"].extend(rs[nv:nv + nt])
        split["train"].extend(rs[nv + nt:])

    out = {
        "version": "lm-v001",
        "seed": seed,
        "source": "curation_manifest.pass",
        "counts": {k: len(v) for k, v in split.items()},
        "train": [r["normalized"] for r in split["train"]],
        "valid": [r["normalized"] for r in split["valid"]],
        "test": [r["normalized"] for r in split["test"]],
    }
    p = Path(out_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out["counts"], ensure_ascii=False))
    return out


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", default="../../library/curation_manifest.jsonl")
    ap.add_argument("--out", default="../../library/splits/lm_v001.json")
    args = ap.parse_args()
    main(args.manifest, args.out)
