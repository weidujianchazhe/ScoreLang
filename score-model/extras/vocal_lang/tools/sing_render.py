# -*- coding: utf-8 -*-
"""自研人声渲染器命令行：曲谱 → 人声 WAV（共振峰后端 / ACV 采样拼接后端）。

    python tools/sing_render.py song.md -o inbox/song/vocal.wav
    python tools/sing_render.py song.md -o out.wav --inst 1 --dump-plan plan.json
    python tools/sing_render.py song.md -o out.wav --tone-semis 0     # 完全按谱面音高
    python tools/sing_render.py song.md -o out.wav --backend acv --bank <acv_bank.json>

它和 `ds_render.py` 的分工：

  · `sing_render.py`（本脚本）**兑现段级语义**——声母/介音/韵腹/韵尾各自的起止时间、
    段级声调、段级转音，都直接落到样本上。两种后端都是「合成声」，但
    `--backend acv` 用的是真人采样（ACV-001），音色真实得多。
  · `ds_render.py` 音色好，但音素表是整韵（`zh/ang`），**韵尾时间会被吞掉**。

所以：听段切得对不对 → 本脚本；要成品音色 → 本脚本的 acv 后端，或引导 MIDI 进 Synthesizer V。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "score-model"
for _p in (ROOT, ROOT / "score" / "audio", ROOT / "score" / "ms", ROOT / "ms/_core",
           ROOT / "score" / "perform", ROOT / "score" / "render", ROOT / "analysis"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import numpy as np


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="自研人声渲染（共振峰后端）")
    ap.add_argument("score", help="曲谱 .md")
    ap.add_argument("-o", "--out", required=True, help="输出 WAV")
    ap.add_argument("--inst", type=int, default=None, help="只渲染该声部（P 编号）")
    ap.add_argument("--backend", default="formant", choices=["formant", "acv"],
                    help="合成后端：formant（纯算法，无依赖）/ acv（ACV-001 真实采样拼接）")
    ap.add_argument("--bank", default=None,
                    help="ACV 采样库索引 json（acv_bank.json）；acv 后端必填")
    ap.add_argument("--tone-semis", type=float, default=1.2,
                    help="声调摆幅（半音，默认 1.2；0 = 完全按谱面音高）")
    ap.add_argument("--vibrato-semis", type=float, default=0.32,
                    help="长音颤音深度（半音，默认 0.32）")
    ap.add_argument("--sr", type=int, default=44100)
    ap.add_argument("--dump-plan", default=None, help="把逐音素时间表写成 JSON")
    args = ap.parse_args(argv)

    import ms
    import ms_sing
    import sing_formant
    import sing_score

    doc = ms.load(args.score)
    sch = sing_score.build_schedule(doc, instrument_id=args.inst)
    if not sch.notes:
        sch = sing_score.build_hum_schedule(doc, instrument_id=args.inst)
    if not sch.notes:
        print("没有可渲染的人声段（检查「## 人声段」或声部类型）", file=sys.stderr)
        return 2

    if args.backend == "acv":
        if not args.bank:
            print("acv 后端需要 --bank <acv_bank.json>（用 audio/acv_bank.py 建库）",
                  file=sys.stderr)
            return 2
        import acv_bank
        import sing_acv

        bank = acv_bank.Bank.load(args.bank)
        extra: list = []
        wav = sing_acv.render(sch, bank, sr=args.sr, tone_semis=args.tone_semis,
                              vibrato_semis=args.vibrato_semis, issues=extra)
        st = bank.stats()
        print(f"采样库：{st['单元']} 个单元 / {st['分段']} 个分段 / "
              f"{st['音素种类']} 种音素 / F0 {st['F0 范围'][0]}–{st['F0 范围'][1]} Hz")
        if extra:
            sch.issues.append({"code": "acv-missing-unit", "severity": "warn",
                               "detail": f"{len(extra)} 个音素在库里找不到，已静音"
                                         f"（示例：{extra[0]}）"})
    else:
        wav = sing_formant.render(sch, sr=args.sr, tone_semis=args.tone_semis,
                                  vibrato_semis=args.vibrato_semis)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    import soundfile as sf
    sf.write(str(out), wav, args.sr)

    n_seg = sch.phones()
    print(f"曲谱：{Path(args.score).resolve()}")
    print(f"音 {len(sch.notes)} 个 / 段 {n_seg} 个"
          f"（声母 {sch.count('initial')} · 介音 {sch.count('medial')} · "
          f"韵腹 {sch.count('nucleus')} · 韵尾 {sch.count('coda')}）")
    print(f"时长 {len(wav) / args.sr:.2f}s；峰值 {float(np.abs(wav).max()):.3f}；"
          f"后端 {args.backend}")
    for i in sch.issues[:6]:
        print(f"  [{i['severity']}] {i['code']} — {i['detail']}")
    if len(sch.issues) > 6:
        print(f"  …… 另有 {len(sch.issues) - 6} 条同类提示")
    print(f"写出：{out}")

    if args.dump_plan:
        p = Path(args.dump_plan)
        p.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "score": str(Path(args.score).resolve()),
            "total_us": sch.total_us,
            "notes": [{
                "event_id": n.event_id, "char": n.char,
                "onset_us": n.onset_us, "end_us": n.end_us,
                "semitone": n.semitone, "tone": n.tone, "turn": n.turn,
                "melisma": n.melisma,
                "phones": [{"phone": p.phone, "kind": p.kind,
                            "start_us": p.start_us, "end_us": p.end_us,
                            "tone": p.tone, "src": p.src}
                           for p in n.phones],
            } for n in sch.notes],
        }
        p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"计划：{p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
