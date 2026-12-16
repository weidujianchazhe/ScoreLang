# -*- coding: utf-8 -*-
"""参照曲目画像：批量导入工程区已下载的曲子，统计 S02 指标分布。

用法：
    python scripts/refs_profile.py --limit 120
输出：
    inbox/refs_profile.json   每曲数据
    inbox/refs_profile.md     汇总（分布/覆盖/失败清单）
说明：
    · 导入是投影（MIDI/MusicXML → MS → ScoreV02），不等于原作品全部信息；
    · 单曲失败不影响整体，记录在 failures。
"""
from __future__ import annotations

import argparse
import json
import statistics as st
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
for _p in (ROOT, *(ROOT / _d for _d in (
        "score", "score/ms", "score/ms/_core", "score/perform", "score/render", "audio", "analyze",
        "importers", "tools"))):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import ms  # noqa: E402

EXTS = (".mid", ".midi", ".musicxml", ".xml")


def _q(vals, p):
    if not vals:
        return None
    s = sorted(vals)
    k = max(0, min(len(s) - 1, int(round((len(s) - 1) * p))))
    return s[k]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(ROOT.parent / "references_public" / "_raw"))
    ap.add_argument("--limit", type=int, default=120)
    ap.add_argument("--out", default=str(ROOT / "docs" / "analysis" / "refs_profile"))
    args = ap.parse_args()

    root = Path(args.root)
    files = sorted(p for p in root.rglob("*") if p.suffix.lower() in EXTS)
    files = files[: args.limit]
    rows, fails = [], []
    t0 = time.perf_counter()
    for i, f in enumerate(files, 1):
        try:
            song = ms.open(str(f))
            rep = ms.report(song)
            m = rep.get("measures") or {}
            cap = rep.get("capability") or {}
            rows.append({
                "file": f.relative_to(root).as_posix(),
                "notes": rep["summary"].get("notes"),
                "bpm": rep["summary"].get("bpm"),
                "instruments": rep["summary"].get("instruments"),
                "facts": m.get("facts") or {},
                "violation_counts": m.get("violation_counts") or {},
                "coverage": m.get("coverage"),
                "sections": len(rep.get("sections") or []),
                "capability": (cap.get("summary") if isinstance(cap, dict) else None),
            })
        except Exception as exc:  # noqa: BLE001
            fails.append({"file": f.relative_to(root).as_posix(),
                          "error": f"{type(exc).__name__}: {exc}"})
        if i % 20 == 0:
            print(f"  {i}/{len(files)} 用时 {time.perf_counter()-t0:.0f}s", flush=True)

    # 汇总
    def col(path):
        out = []
        for r in rows:
            cur = r
            for k in path:
                cur = (cur or {}).get(k) if isinstance(cur, dict) else None
            if isinstance(cur, (int, float)):
                out.append(float(cur))
        return out

    metric_names = set()
    for r in rows:
        metric_names.update((r["metrics"] or {}).keys())
    meas_names = set()
    for r in rows:
        meas_names.update((r["measurements"] or {}).keys())

    summary = {"files_total": len(files), "ok": len(rows), "failed": len(fails),
               "elapsed_s": round(time.perf_counter() - t0, 1),
               "notes_total": sum(int(r["notes"] or 0) for r in rows),
               "metrics": {}, "measurements": {}}
    for m in sorted(metric_names):
        vals = col(["metrics", m])
        if vals:
            summary["metrics"][m] = {
                "n": len(vals), "mean": round(st.mean(vals), 3),
                "p10": round(_q(vals, 0.1), 3), "median": round(st.median(vals), 3),
                "p90": round(_q(vals, 0.9), 3)}
    for m in sorted(meas_names):
        vals = []
        for r in rows:
            x = (r["measurements"] or {}).get(m) or {}
            if m == "technique_density":
                v = x.get("per_note")
            elif m == "expectation_release":
                v = x.get("peak_at")
            else:
                v = None
            if isinstance(v, (int, float)):
                vals.append(float(v))
        if vals:
            summary["measurements"][m] = {
                "n": len(vals), "mean": round(st.mean(vals), 3),
                "p10": round(_q(vals, 0.1), 3), "median": round(st.median(vals), 3),
                "p90": round(_q(vals, 0.9), 3)}

    out_base = Path(args.out)
    out_base.parent.mkdir(parents=True, exist_ok=True)
    (out_base.with_suffix(".json")).write_text(
        json.dumps({"summary": summary, "rows": rows, "failures": fails},
                   ensure_ascii=False, indent=2), encoding="utf-8")

    from collections import Counter as _C
    inst_dist = dict(sorted(_C(int(r["instruments"] or 0) for r in rows).items()))
    lines = ["# 参照曲目画像（自动生成）", "",
             f"- 文件：{summary['files_total']}（成功 {summary['ok']}；失败 {summary['failed']}）",
             f"- 音符总数：{summary['notes_total']}",
             f"- 乐器数分布（0/1/2…）：{inst_dist}",
             f"- 耗时：{summary['elapsed_s']}s", "",
             "> 导入是投影，数据只代表“从这些曲子投影出来的结构”，不是原作品全部信息。",
             "", "## 质量指标分布（0..1，越高表示越接近公式定义的“好形态”）", "",
             "| 指标 | n | 均值 | p10 | 中位 | p90 |", "|---|---|---|---|---|---|"]
    for m, v in summary["metrics"].items():
        lines.append(f"| {m} | {v['n']} | {v['mean']} | {v['p10']} | {v['median']} | {v['p90']} |")
    lines += ["", "## 测量值分布（不是评分）", "",
              "| 测量 | n | 均值 | p10 | 中位 | p90 |", "|---|---|---|---|---|---|"]
    for m, v in summary["measurements"].items():
        lines.append(f"| {m} | {v['n']} | {v['mean']} | {v['p10']} | {v['median']} | {v['p90']} |")
    lines += ["", "## 数据质量提示（读数据前必看）", "",
              f"- 指标覆盖（n/{summary['ok']}）：" +
              "；".join(f"{k}={v['n']}" for k, v in summary["metrics"].items()), "",
              "- `technique_density` 全为 0：MIDI/MusicXML 导入不携带奏法/转折，"
              "测量只对“手写谱（ms.start）”有意义；",
              "- `ending_voices` 只对**不同乐器**的编制评估；钢琴左右手（同类型）不评；",
              "- `phrasing`/`structure` 中位数偏低：多为导入投影的分段差异，"
              "说明这两项在“导入数据”上需要单独校准；",
              "- 本数据只代表“投影后的结构”，不能直接当作原作品评价。", ""]
    if fails:
        lines += ["", "## 失败清单（前 20）", ""]
        lines += [f"- `{x['file']}`：{x['error']}" for x in fails[:20]]
    (out_base.with_suffix(".md")).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\n完成 {summary['ok']}/{summary['files_total']}，失败 {summary['failed']}，"
          f"耗时 {summary['elapsed_s']}s")
    print("输出:", out_base.with_suffix(".md"), "|", out_base.with_suffix(".json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
