# -*- coding: utf-8 -*-
"""渲染计划与匹配：曲谱 → RenderPlan → RenderJob → 报告。

**工程外工具**：只做计划与匹配，不出音频。出声仍由 ds_render / midi_to_wav /
你自己的适配器负责，它们按作业里的命令模板被调用。

用法
----
    python tools/render_plan.py song.md                    # 生成计划+作业+报告
    python tools/render_plan.py song.md --explain          # 另打印每个候选的评分
    python tools/render_plan.py song.md --policy strict    # 任何缺失都阻塞
    python tools/render_plan.py song.md --emit-midi --bpm 96
    python tools/render_plan.py --list-renderers           # 看能力表与依赖状态

产物（默认 `out/<曲名>/`）
    <曲名>.renderplan.json   与引擎无关的"要听见什么"
    <曲名>.renderjob.json    每轨选了谁、降级什么、命令模板、母带目标、门禁
    <曲名>.render-report.md  人读的报告（分配/阻塞/降级/自检/母带/门禁）

退出码
    0  全部可渲染（可能有降级）
    2  有阻塞项（结构性要求兑现不了）
    1  输入/运行错误
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "score-model"
for _d in (ROOT, ROOT / "ms/_core", ROOT / "perform", ROOT / "render",
           ROOT / "audio", ROOT / "analyze"):
    if str(_d) not in sys.path:
        sys.path.insert(0, str(_d))

import ms                      # noqa: E402  （触发路径引导）
import ms_render_match as mt   # noqa: E402
import ms_render_plan as rp    # noqa: E402


def _print_renderers() -> None:
    reg = mt.load_registry()
    print(f"{'id':24} {'kind':8} {'角色':18} {'质量':4} {'成本':4} 状态  说明")
    print("-" * 108)
    for r in reg:
        roles = ",".join(r.get("roles") or [])
        state = "✅" if r.get("ready") else "❌"
        note = r.get("notes", "")
        if not r.get("ready"):
            note = "缺：" + "、".join(m["what"] for m in r.get("missing", []))
        if r.get("test_only"):
            note = "【测试用】" + note
        elif r.get("experimental"):
            note = "【实验】" + note
        print(f"{r['id']:24} {r.get('kind',''):8} {roles:18} "
              f"{r.get('quality',1):>4} {r.get('cost',1):>4} {state}   {note}")


def _emit_midi(doc, out_dir: Path, stem: str, bpm: float) -> list[Path]:
    import ms_midi
    time_base_us = int(round(60_000_000 / float(bpm)))
    files, _report = ms_midi.write_midi_files(doc, time_base_us=time_base_us)
    paths = []
    for i, blob in enumerate(files):
        p = out_dir / (f"{stem}.mid" if i == 0 else f"{stem}.part{i + 1}.mid")
        p.write_bytes(blob)
        paths.append(p)
    return paths


def _explain(job: dict) -> None:
    print("\n候选评分（分数 = 覆盖×权重 + 质量 + 成本；仅同角色参与）")
    for t in job["tracks"]:
        print(f"\n  {t['track']} · {t['role']} · {t['instrument']}")
        for b in job["blocked"]:
            if b["track"] == t["track"]:
                for c in b["candidates"]:
                    why = "；".join(c["reasons"]) or "可用"
                    print(f"    ⛔ {c['renderer']:24} {c['status']:9} {why}")
        if t["renderer"]:
            print(f"    → {t['renderer']} ({t['status']})")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="渲染计划与渲染器匹配（曲谱 → 作业）")
    ap.add_argument("score", nargs="?", help="曲谱 .md")
    ap.add_argument("--out", help="输出目录（默认 out/<曲名>/）")
    ap.add_argument("--policy", default=mt.DEFAULT_POLICY, choices=sorted(mt.POLICIES),
                    help="降级策略（默认 balanced）")
    ap.add_argument("--exclude", default="", help="排除的渲染器 id，逗号分隔")
    ap.add_argument("--registry", default="", help="额外能力表 JSON（逗号分隔）")
    ap.add_argument("--emit-midi", action="store_true", help="同时导出 MIDI（给采样引擎用）")
    ap.add_argument("--bpm", type=float, default=120.0, help="导出 MIDI 用的 BPM（默认 120）")
    ap.add_argument("--explain", action="store_true", help="打印候选评分与阻塞原因")
    ap.add_argument("--list-renderers", action="store_true", help="列出渲染器能力与依赖状态")
    ap.add_argument("--allow-blocked", action="store_true", help="有阻塞也返回 0")
    ap.add_argument("--quiet", action="store_true", help="只写文件，不打印摘要")
    args = ap.parse_args(argv)

    if args.list_renderers:
        _print_renderers()
        return 0
    if not args.score:
        ap.error("需要曲谱路径（或用 --list-renderers）")

    score = Path(args.score).resolve()
    if not score.is_file():
        print(f"找不到曲谱：{score}", file=sys.stderr)
        return 1

    try:
        doc = ms.load(score)
    except Exception as e:
        print(f"读谱失败：{e}", file=sys.stderr)
        return 1

    plan = rp.build(doc, str(score))
    extra = [p for p in args.registry.split(",") if p.strip()] if args.registry else []
    registry = mt.load_registry(extra)
    exclude = tuple(x.strip() for x in args.exclude.split(",") if x.strip())
    job = mt.match_plan(plan, registry, args.policy, exclude)

    out_dir = Path(args.out).resolve() if args.out else Path.cwd() / "out" / score.stem
    out_dir.mkdir(parents=True, exist_ok=True)
    plan_path = out_dir / f"{score.stem}.renderplan.json"
    job_path = out_dir / f"{score.stem}.renderjob.json"
    report_path = out_dir / f"{score.stem}.render-report.md"
    plan_path.write_text(rp.dumps(plan), encoding="utf-8")
    job_path.write_text(json.dumps(job, ensure_ascii=False, indent=2), encoding="utf-8")
    report_path.write_text(mt.report_markdown(plan, job), encoding="utf-8")

    mids = _emit_midi(doc, out_dir, score.stem, args.bpm) if args.emit_midi else []

    if not args.quiet:
        print(f"曲谱：{score}")
        print(f"计划：{plan['stats']['tracks']} 轨 / {plan['stats']['events']} 音 / "
              f"{plan['stats']['syllables']} 音节；时长 {plan['timeline']['duration_s']} s")
        print(f"策略：{job['policy']}（{job['policy_desc']}）")
        print(f"结论：{job['status']}")
        for t in job["tracks"]:
            mark = {"ok": "✅", "degraded": "⚠️", "blocked": "⛔"}.get(t["status"], "?")
            degr = "、".join(d["token"] for d in t["degradations"])
            print(f"  {mark} {t['track']:4} {t['role']:10} → {t['renderer'] or '—':22}"
                  f" {t['status']}" + (f"  降级：{degr}" if degr else ""))
        for b in job["blocked"]:
            print(f"  ⛔ 阻塞 {b['track']}：{b['hint']}")
        if args.explain:
            _explain(job)
        print(f"\n写出：\n  {plan_path}\n  {job_path}\n  {report_path}")
        for p in mids:
            print(f"  {p}")

    if job["status"] == "blocked" and not args.allow_blocked:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
