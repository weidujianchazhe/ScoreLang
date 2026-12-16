# -*- coding: utf-8 -*-
"""语料审计：只读白名单批次，验 MS / 转换 / token 往返，输出去重清单。"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
for _p in (_ROOT, _ROOT / "analysis", _ROOT / "score",
           _ROOT / "score" / "ms", _ROOT / "score" / "ms" / "_core",
           _ROOT / "score" / "perform", _ROOT / "model"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import ms_md
import ms_to_s02
import tokenizer


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def normalize_source(path, *, time_base_us=500_000):
    p = Path(path)
    rec = {"source": str(p), "status": "pass", "errors": []}
    try:
        text = p.read_text(encoding="utf-8")
        # 公开源里常见的旧乐器 ID：P1/P2 → 1/2
        text = re.sub(r"^\| P(\d+) \|", lambda m: f"| {int(m.group(1))} |",
                      text, flags=re.M)
        doc = ms_md.loads(text)
        score, gaps = ms_to_s02.to_s02(doc, time_base_us=time_base_us)
        toks = tokenizer.tokenize(score)
        back = tokenizer.to_score(toks)
        rec.update({
            "notes": len(score.notes),
            "bars": max([n.measure for n in score.notes] + [0]) + 1,
            "tokens": len(toks),
            "roundtrip_notes": len(back.notes),
            "gaps": [g.get("code") for g in gaps],
        })
        if len(back.notes) != len(score.notes):
            rec["status"] = "reject"
            rec["errors"].append("token 往返音符数不一致")
    except Exception as e:
        rec["status"] = "reject"
        rec["errors"].append(str(e))
        return rec, None
    return rec, ms_md.dumps(doc)


def build_manifest(library, *, batches=("ref-classical", "ref-mutopia", "ref-piano100"),
                   normalize_out=None):
    lib = Path(library)
    rows, seen = [], {}
    for tag in batches:
        idx = lib / "batches" / tag / "index.json"
        if not idx.exists():
            continue
        data = json.loads(idx.read_text(encoding="utf-8"))
        for item in data.get("runs", []):
            rid = item["run_id"]
            src = Path(item.get("run_dir", "")) / "source.md"
            if not src.exists():
                src = lib / "pieces" / rid.rsplit("-", 2)[0] / "source.md"
            if not src.exists():
                continue
            h = sha256(src)
            rec, normalized = normalize_source(src)
            rec.update({"run_id": rid, "batch": tag, "sha256": h})
            if normalize_out and rec["status"] == "pass":
                nd = Path(normalize_out)
                nd.mkdir(parents=True, exist_ok=True)
                np = nd / f"{rid}.md"
                np.write_text(normalized, encoding="utf-8")
                rec["normalized"] = str(np)
            if h in seen:
                rec["status"] = "duplicate"
                rec["duplicate_of"] = seen[h]
            else:
                seen[h] = rid
            rows.append(rec)
    return rows


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--library", default="../../library")
    ap.add_argument("--out", default="../../library/curation_manifest.jsonl")
    ap.add_argument("--normalize-out", default=None)
    ap.add_argument("--batches", nargs="+",
                    default=["ref-classical", "ref-mutopia", "ref-piano100"])
    args = ap.parse_args(argv)
    rows = build_manifest(args.library, batches=args.batches,
                          normalize_out=args.normalize_out)
    out = Path(args.out)
    out.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
                   encoding="utf-8")
    s = {}
    for r in rows:
        s[r["status"]] = s.get(r["status"], 0) + 1
    print(json.dumps({"total": len(rows), "status": s, "out": str(out)},
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
