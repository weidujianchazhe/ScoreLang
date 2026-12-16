# -*- coding: utf-8 -*-
"""指标校准：在参照曲目上测“原始量”分布，用于定阈值（工程区专用）。

用法：
    python scripts/calibrate_metrics.py --limit 80
输出：
    docs/analysis/metric_calibration.md / .json
说明：
    只测原始量（句长/音区波动/密度 CV/难度占比），不改公式；
    校准结果用来修订 s02_quality 的阈值常量。
"""
from __future__ import annotations

import argparse
import json
import statistics as st
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
for _p in (ROOT, *(ROOT / _d for _d in (
        "score", "score/ms", "score/ms/_core", "score/perform", "score/render", "audio", "analyze",
        "importers", "tools"))):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import ms  # noqa: E402
from ms_to_s02 import to_s02  # noqa: E402
import s02_api  # noqa: E402

EXTS = (".mid", ".midi", ".musicxml", ".xml")


def pct(vals, p):
    if not vals:
        return None
    s = sorted(vals)
    k = max(0, min(len(s) - 1, int(round((len(s) - 1) * p))))
    return round(s[k], 3)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(ROOT.parent / "references_public" / "_raw"))
    ap.add_argument("--limit", type=int, default=80)
    ap.add_argument("--out", default=str(ROOT / "docs" / "analysis" / "metric_calibration"))
    args = ap.parse_args()

    files = sorted(p for p in Path(args.root).rglob("*")
                   if p.suffix.lower() in EXTS)[: args.limit]
    rows = []
    for f in files:
        try:
            song = ms.open(str(f))
            score, _ = to_s02(song._doc,
                              time_base_us=int(round(60_000_000 / song.bpm)))
            p = s02_api.build_payload(score)
            ph = p.get("phrases") or []
            plens = [max(1, int(x.get("end_bar", 0)) - int(x.get("start_bar", 0)) + 1)
                     for x in ph]
            wins = p.get("windows") or []
            cents = [float(w.get("centroid") or 0.0) for w in wins]
            dens = [float(w.get("density") or 0.0) for w in wins]
            hards = [float(w.get("hard") or 0.0) for w in wins]
            harm = p.get("harmony") or {}
            c = float(harm.get("contrary") or 0)
            sim = float(harm.get("similar") or 0)
            contr_ratio = c / max(1.0, c + sim) if (c + sim) > 0 else None
            notes_n = max(1, int((p.get("summary") or {}).get("notes") or 0))
            chrom = sum(1 for e in (p.get("perturbations") or {}).get("events", [])
                        if e.get("kind") == "chromatic")
            vr = (p.get("summary") or {}).get("vel_range") or [0, 0]
            vel_diff = (float(vr[1]) - float(vr[0])) / 1000.0 if len(vr) == 2 else None
            last_drop = None
            if len(p.get("sections") or []) >= 2 and p.get("windows"):
                last = p["sections"][-1]
                lf = last.get("features") or {}
                all_d = [float(w.get("density") or 0.0) for w in p["windows"]]
                all_c = [float(w.get("centroid") or 0.0) for w in p["windows"]]
                if all_d and lf.get("density") is not None:
                    last_drop = (st.mean(all_d) - float(lf["density"])) / max(1e-6, st.mean(all_d))
            secs = p.get("sections") or []
            tens = [float((x.get("dims") or {}).get("tension") or 0.0) for x in secs]
            tension_std = round(st.pstdev(tens), 3) if len(tens) >= 2 else None
            peak_pos = None
            if len(tens) >= 2:
                peak_pos = round(max(range(len(tens)), key=lambda i: tens[i])
                                 / (len(tens) - 1), 3)
            first_last = None
            if len(secs) >= 3:
                def dv(x):
                    return [float((x.get("dims") or {}).get(k) or 0.0)
                            for k in ("tension", "drive", "space", "bright")]
                d0, dN = dv(secs[0]), dv(secs[-1])
                first_last = round((sum((a - b) ** 2 for a, b in zip(d0, dN)) ** 0.5) / 2.0, 3)
            rows.append({
                "file": f.name,
                "tension_std": tension_std,
                "peak_pos": peak_pos,
                "first_last_dist": first_last,
                "contrary_ratio": round(contr_ratio, 4) if contr_ratio is not None else None,
                "chrom_ratio": round(chrom / notes_n, 4),
                "vel_diff": round(vel_diff, 3) if vel_diff is not None else None,
                "ending_drop": round(last_drop, 3) if last_drop is not None else None,
                "phrase_n": len(plens),
                "phrase_mean_len": round(st.mean(plens), 2) if plens else None,
                "centroid_std": round(st.pstdev(cents), 2) if len(cents) >= 2 else None,
                "density_cv": (round(st.pstdev(dens) / max(1e-6, st.mean(dens)), 3)
                               if len(dens) >= 2 and st.mean(dens) > 0 else None),
                "hard_ratio": round(sum(1 for h in hards if h > 0) / max(1, len(hards)), 3)
                if hards else None,
            })
        except Exception:
            continue

    def col(k):
        return [r[k] for r in rows if isinstance(r.get(k), (int, float))]

    stats = {}
    for k in ("phrase_n", "phrase_mean_len", "centroid_std", "density_cv",
          "hard_ratio", "contrary_ratio", "chrom_ratio", "vel_diff",
          "ending_drop", "tension_std", "peak_pos", "first_last_dist"):
        v = col(k)
        stats[k] = {"n": len(v), "p10": pct(v, 0.1), "p25": pct(v, 0.25),
                    "median": pct(v, 0.5), "p75": pct(v, 0.75), "p90": pct(v, 0.9)}
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".json").write_text(
        json.dumps({"stats": stats, "rows": rows}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    lines = ["# 指标原始量校准（工程区）", "",
             f"样本：{len(rows)} 首", "",
             "| 原始量 | n | p10 | p25 | 中位 | p75 | p90 |",
             "|---|---|---|---|---|---|---|"]
    for k, v in stats.items():
        lines.append(f"| {k} | {v['n']} | {v['p10']} | {v['p25']} | {v['median']} | {v['p75']} | {v['p90']} |")
    lines += ["", "用途：把 `s02_quality` 的固定阈值改成“参照分布区间”，避免饱和/全 0。"]
    out.with_suffix(".md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("样本:", len(rows))
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    print("输出:", out.with_suffix(".md"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
