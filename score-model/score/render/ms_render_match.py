# -*- coding: utf-8 -*-
"""渲染器能力登记与匹配：RenderPlan → RenderJob。

匹配不是"找一个能出声音的程序"，而是**逐条核对计划里的要求**：

    计划要求（token + 严重度）  ×  渲染器能力（token 集合 + 复音上限）

三种结论，绝不静默：
  · `ok`        全部兑现
  · `degraded`  有非结构性要求没兑现，**逐条写进 degradations**（听得出，但曲子结构成立）
  · `blocked`   有结构性要求没兑现（音色/语言/复音/段级时序）→ 不给这个渲染器

策略只决定"哪些严重度可以降级"，不决定"能不能假装做到"：
  · `strict`    任何缺失都阻塞（出版/验收用）
  · `balanced`  结构性阻塞；audible / cosmetic 降级并留痕（日常用）
  · `fast`      结构性阻塞；其余降级，且更看重成本（草稿用）

能力表是**声明**，不是探测结果。`requires` 只检查依赖在不在，
不检查"这个声库听起来好不好"——后者只能由 S02/试听/验收门禁回答。
"""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path

import ms_render_plan as rp

# ── 策略 ──────────────────────────────────────────────────────────
POLICIES = {
    "strict": {"allow": [], "weights": {"coverage": 65, "quality": 25, "cost": 10},
               "desc": "任何缺失都阻塞；用于出版/交付验收"},
    "balanced": {"allow": [rp.SEV_AUDIBLE, rp.SEV_COSMETIC],
                 "weights": {"coverage": 55, "quality": 25, "cost": 20},
                 "desc": "结构性要求必须兑现；其余降级并留痕"},
    "fast": {"allow": [rp.SEV_AUDIBLE, rp.SEV_COSMETIC],
             "weights": {"coverage": 40, "quality": 15, "cost": 45},
             "desc": "草稿优先出结果与成本；降级全部留痕"},
}

DEFAULT_POLICY = "balanced"


# ══════════════════════════════════════════════════════════════════
# 1. 路径与内置能力表
# ══════════════════════════════════════════════════════════════════

def tools_root() -> Path:
    """外部工具根目录：默认 `<工作区>/../tools`，可用 SCORE_TOOLS_ROOT 覆盖。"""
    env = os.environ.get("SCORE_TOOLS_ROOT")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[2].parent / "tools"


def _first(*cands: Path) -> Path:
    for c in cands:
        if c.exists():
            return c
    return cands[0]


def _sfizz() -> Path:
    return Path(os.environ.get("SCORE_SFIZZ")
                or tools_root() / "sfizz" / "bin" / "Release" / "sfizz_render.exe")


def _salamander() -> Path:
    env = os.environ.get("SCORE_SFZ")
    if env:
        return Path(env)
    base = tools_root() / "soundfonts" / "salamander"
    return _first(base / "SalamanderGrandPianoV3_44.1khz16bit" / "SalamanderGrandPianoV3.sfz",
                  base / "SalamanderGrandPiano.sfz")


def _fluidsynth() -> Path:
    env = os.environ.get("SCORE_FLUID")
    if env:
        return Path(env)
    hits = sorted(tools_root().glob("fluidsynth/*/bin/fluidsynth.exe"))
    return hits[0] if hits else tools_root() / "fluidsynth" / "bin" / "fluidsynth.exe"


def _arachno() -> Path:
    env = os.environ.get("SCORE_SF2")
    if env:
        return Path(env)
    return _first(tools_root() / "soundfonts" / "arachno" /
                  "Arachno SoundFont - Version 1.0.sf2",
                  tools_root() / "soundfonts" / "fluid" / "FluidR3 GM2-2.SF2")


def _voicebank() -> Path:
    return Path(os.environ.get("SCORE_VOICEBANK")
                or tools_root() / "vocal" / "voicebanks" / "Qixuan")


def _vocoder() -> Path:
    return Path(os.environ.get("SCORE_VOCODER")
                or tools_root() / "vocal" / "deps" / "nsf_hifigan" / "nsf_hifigan.onnx")


def builtin_renderers() -> list[dict]:
    """内置能力表。改这里 = 声明"这个引擎兑现哪些要求"。

    `features` 是 token 集合，支持两种通配：
      · `"*"`          全部支持（只给测试合成器，别给成品引擎）
      · `"instrument.*"` 前缀通配
    """
    return [
        {
            "id": "sfizz-salamander",
            "name": "sfizz + Salamander Grand",
            "kind": "sampled",
            "roles": ["instrument"],
            "features": [
                "instrument.acoustic_grand_piano",
                "gm.program.0",
                "pedal.sustain",
                "curve.dynamics",
                "turn.retrigger",
                "excite.impulse",
            ],
            "max_polyphony": 12,
            "quality": 5,
            "cost": 2,
            "requires": [
                {"path": str(_sfizz()), "kind": "file", "what": "sfizz_render"},
                {"path": str(_salamander()), "kind": "file", "what": "Salamander SFZ"},
            ],
            "adapter": {
                "stage": "midi",
                "argv": ["{sfizz}", "--use-eot", "--sfz", "{sfz}", "--midi", "{midi}",
                         "--wav", "{wav}", "--samplerate", "{sr}"],
                "params": {"sfizz": str(_sfizz()), "sfz": str(_salamander()), "sr": 44100},
            },
            "notes": "纯钢琴首选。只认钢琴；管弦乐/鼓组请用 GM 路径。",
        },
        {
            "id": "fluidsynth-arachno",
            "name": "FluidSynth + Arachno GM",
            "kind": "sampled",
            "roles": ["instrument"],
            "features": [
                "instrument.*",
                "gm.program.*",
                "percussion.kit",
                "pedal.sustain",
                "pedal.sostenuto",
                "pedal.una_corda",
                "pedal.sordino",
                "pedal.hihat",
                "curve.dynamics",
                "turn.retrigger",
                "excite.impulse",
            ],
            "max_polyphony": 16,
            "quality": 3,
            "cost": 1,
            "requires": [
                {"path": str(_fluidsynth()), "kind": "file", "what": "fluidsynth"},
                {"path": str(_arachno()), "kind": "file", "what": "Arachno SF2"},
            ],
            "adapter": {
                "stage": "midi",
                # -g 0.6：给 14 轨编制留 ~1dB headroom；-g 0.9 实测会削波 1003 个样本
                "argv": ["{fluid}", "-ni", "-F", "{wav}", "-r", "{sr}", "-g", "0.6",
                         "-o", "synth.reverb.active=1",
                         "-o", "synth.reverb.room-size=0.75",
                         "-o", "synth.reverb.level=0.7",
                         "{sf2}", "{midi}"],
                "params": {"fluid": str(_fluidsynth()), "sf2": str(_arachno()), "sr": 44100},
            },
            "notes": "多乐器/鼓组兜底。音色一般但覆盖全 GM；管弦乐编制优先它。",
        },
        {
            "id": "diffsinger-qixuan",
            "name": "DiffSinger 绮萱（实验）",
            "kind": "neural",
            "roles": ["vocal"],
            "features": [
                "vocal.zh",
                "vocal.initial",
                "vocal.medial",
                "vocal.nucleus",
                "vocal.coda",
                "vocal.melisma",
            ],
            "max_polyphony": 1,
            "quality": 4,
            "cost": 3,
            "experimental": True,
            "requires": [
                {"path": str(_voicebank()), "kind": "dir", "what": "绮萱声库"},
                {"path": str(_vocoder()), "kind": "file", "what": "nsf_hifigan 声码器"},
                {"path": "onnxruntime", "kind": "module", "what": "onnxruntime"},
            ],
            "adapter": {
                "stage": "score",
                "argv": ["{python}", "{ds_render}", "{score}", "-o", "{wav}",
                         "--voicebank", "{voicebank}", "--vocoder", "{vocoder}"],
                "params": {"ds_render": str(Path(__file__).resolve().parents[2] /
                                            "tools" / "ds_render.py"),
                           "voicebank": str(_voicebank()),
                           "vocoder": str(_vocoder())},
            },
            "notes": ("只兑现逐字歌词：不采用 MS 提供的**段级起止时间**，"
                      "也不消费段级声调。多段音节（声母+介音+主元音+韵尾）会被判阻塞，"
                      "这是能力缺口，不是配置问题。"),
        },
        {
            "id": "ms-sing-hum",
            "name": "内置人声合成（哼唱，实验）",
            "kind": "synth",
            "roles": ["vocal"],
            "features": ["vocal.hum"],
            "max_polyphony": 1,
            "quality": 1,
            "cost": 0,
            "experimental": True,
            "requires": [{"path": "numpy", "kind": "module", "what": "numpy"}],
            "adapter": {"stage": "score", "argv": [], "params": {}},
            "notes": "仅用于没有歌词的声乐轨（哼唱）。只验证结构，不可当成品音色。",
        },
        {
            "id": "ms-sing-formant",
            "name": "内置人声合成（共振峰，自研）",
            "kind": "synth",
            "roles": ["vocal"],
            "features": ["vocal.segment_timing", "vocal.tone", "vocal.turn",
                         "vocal.coda", "vocal.hum"],
            "max_polyphony": 1,
            "quality": 2,
            "cost": 1,
            "experimental": True,
            "requires": [{"path": "numpy", "kind": "module", "what": "numpy"}],
            "adapter": {"stage": "score", "argv": [], "params": {}},
            "notes": ("**唯一能兑现韵尾时间的后端**：DiffSinger 音素表没有 ng 单音，"
                      "SynthV 也是整韵；自研共振峰按段合成，声母/介音/韵腹/韵尾的起止"
                      "与段级声调都落到样本上。音色是合成的（不是成品音色），"
                      "定位是「写完谱立刻听段切得对不对」的自检通道。"),
        },
        {
            "id": "builtin-synth",
            "name": "内置合成器（测试）",
            "kind": "synth",
            "roles": ["instrument"],
            "features": ["*"],
            "max_polyphony": 32,
            "quality": 1,
            "cost": 0,
            "test_only": True,
            "requires": [],
            "adapter": {"stage": "spec", "argv": [], "params": {}},
            "notes": "只用于接口测试；**不要用它判断成品听感**。",
        },
    ]


# ══════════════════════════════════════════════════════════════════
# 2. 依赖探测
# ══════════════════════════════════════════════════════════════════

def probe(renderer: dict) -> dict:
    missing = []
    for req in renderer.get("requires", []) or []:
        kind = req.get("kind", "file")
        p = req.get("path", "")
        ok = False
        if kind == "module":
            try:
                ok = importlib.util.find_spec(p) is not None
            except (ImportError, ValueError):
                ok = False
        elif kind == "dir":
            ok = Path(p).is_dir()
        else:
            ok = Path(p).is_file()
        if not ok:
            missing.append({"what": req.get("what", p), "path": p, "kind": kind})
    return {"ready": not missing, "missing": missing}


def load_registry(extra_paths: list | None = None) -> list[dict]:
    """内置表 + 外部 JSON（同 id 覆盖）。外部文件形如 `[{"id": ...}, ...]`。"""
    items = {r["id"]: dict(r) for r in builtin_renderers()}
    paths = list(extra_paths or [])
    env = os.environ.get("SCORE_RENDERERS")
    if env:
        paths.append(env)
    default = Path(__file__).resolve().parent / "renderers.local.json"
    if default.is_file():
        paths.append(str(default))
    for p in paths:
        try:
            blob = json.loads(Path(p).read_text(encoding="utf-8"))
        except Exception:
            continue
        for r in blob if isinstance(blob, list) else blob.get("renderers", []):
            if r.get("id"):
                merged = dict(items.get(r["id"], {}))
                merged.update(r)
                merged["_source"] = str(p)
                items[r["id"]] = merged
    out = list(items.values())
    for r in out:
        r.update(probe(r))
    return out


# ══════════════════════════════════════════════════════════════════
# 3. 单轨匹配
# ══════════════════════════════════════════════════════════════════

def supports(renderer: dict, token: str) -> bool:
    feats = renderer.get("features") or []
    if "*" in feats or token in feats:
        return True
    for f in feats:
        if isinstance(f, str) and f.endswith(".*") and token.startswith(f[:-1]):
            return True
    return False


def _role_ok(renderer: dict, role: str) -> bool:
    return role in (renderer.get("roles") or [])


def evaluate(track: dict, renderer: dict, policy: str = DEFAULT_POLICY) -> dict:
    """一个轨 × 一个渲染器 → 结论（不选，只判）。"""
    pol = POLICIES.get(policy) or POLICIES[DEFAULT_POLICY]
    reqs = track.get("requirements") or []
    missing = [q for q in reqs if not supports(renderer, q["token"])]
    poly_need = int((track.get("stats") or {}).get("max_polyphony") or 1)
    poly_cap = int(renderer.get("max_polyphony") or 1)
    poly_ok = poly_need <= poly_cap

    reasons = []
    if not _role_ok(renderer, track["role"]):
        reasons.append(f"角色不匹配：需要 {track['role']}")
    if not renderer.get("ready", False):
        reasons.append("依赖缺失：" + "、".join(m["what"] for m in renderer.get("missing", [])))
    if not poly_ok:
        reasons.append(f"复音不足：需要 {poly_need}，上限 {poly_cap}")

    structural = [q for q in missing if q["severity"] == rp.SEV_STRUCTURAL]
    other = [q for q in missing if q["severity"] != rp.SEV_STRUCTURAL]
    blocked_missing = structural + [q for q in other if q["severity"] not in pol["allow"]]

    if reasons or blocked_missing:
        status = "blocked"
        for q in structural:
            reasons.append(f"结构性要求未兑现：{q['token']}（{q['detail']}）")
        for q in other:
            if q["severity"] not in pol["allow"]:
                reasons.append(f"{q['severity']} 要求未兑现且策略 {policy} 不允许降级：{q['token']}")
    else:
        status = "degraded" if other else "ok"

    total = max(1, len(reqs))
    coverage = (total - len(missing)) / total
    w = pol["weights"]
    score = (w["coverage"] * coverage
             + w["quality"] * (float(renderer.get("quality", 1)) / 5.0)
             + w["cost"] * (1.0 - min(int(renderer.get("cost", 5)), 5) / 5.0))
    score -= 6.0 * len([q for q in other if q["severity"] == rp.SEV_AUDIBLE])
    score -= 2.0 * len([q for q in other if q["severity"] == rp.SEV_COSMETIC])

    return {
        "renderer": renderer["id"],
        "status": status,
        "score": round(max(0.0, score), 2),
        "missing": missing,
        "degradations": [{"token": q["token"], "severity": q["severity"],
                          "detail": q["detail"]} for q in other] if status != "blocked" else [],
        "reasons": reasons if status == "blocked" else [],
        "polyphony": {"need": poly_need, "cap": poly_cap, "ok": poly_ok},
    }


def match_track(track: dict, registry: list[dict], policy: str = DEFAULT_POLICY,
                exclude: tuple = (), chosen: dict | None = None) -> dict:
    """为一个轨选渲染器。`chosen` = 已分配 {renderer_id: 轨数}，用于减少拆分。"""
    chosen = chosen or {}
    results = []
    for r in registry:
        if r["id"] in exclude:
            continue
        if not _role_ok(r, track["role"]):
            continue
        results.append(evaluate(track, r, policy))
    for item in results:
        if item["status"] != "blocked" and chosen.get(item["renderer"]):
            item["score"] = round(item["score"] + 3.0, 2)   # 复用已有引擎，少一次分轨
            item["reused"] = True
    results.sort(key=lambda x: (-x["score"], x["renderer"]))
    ok = [r for r in results if r["status"] != "blocked"]
    best = ok[0] if ok else None
    return {
        "track": track["id"],
        "role": track["role"],
        "instrument": track["instrument"]["type"],
        "chosen": best,
        "candidates": results,
        "blocked": best is None,
    }


# ══════════════════════════════════════════════════════════════════
# 4. 整曲匹配 → 作业
# ══════════════════════════════════════════════════════════════════

GATES = [
    {"id": "plan.coverage", "stage": "plan", "blocking": True,
     "check": "每个事件恰好属于一条轨；段的时间和 = 音符时长"},
    {"id": "render.no_empty_track", "stage": "render", "blocking": True,
     "check": "计划里有音符的轨，渲染结果必须有声音"},
    {"id": "audio.duration", "stage": "audio", "blocking": True,
     "check": "|实际时长 − 计划时长 − 尾音余量| ≤ 0.3s"},
    {"id": "audio.clip", "stage": "audio", "blocking": True,
     "check": "真峰值 ≤ 母带目标，削波样本数 = 0"},
    {"id": "audio.silence", "stage": "audio", "blocking": True,
     "check": "计划有音符覆盖的区间内无 > 50ms 意外静音（谱面休止不算）"},
    {"id": "vocal.f0", "stage": "vocal", "blocking": True,
     "check": "有声帧自相关基频与目标半音偏差 ≤ 50 cents 的帧占比 ≥ 80%"},
    {"id": "vocal.lyrics", "stage": "vocal", "blocking": False,
     "check": "Whisper 转写（先裁前后静音）字准确率 ≥ 0.7"},
]


def master_profile(plan: dict) -> dict:
    """母带目标：两种路径共用一套参数口径，只调目标值。"""
    has_vocal = any(t["role"] == "vocal" for t in plan["tracks"])
    return {
        "profile": "song" if has_vocal else "concert",
        "sample_rate": 44100,
        "channels": 2,
        "target_true_peak_dbfs": -1.0,
        "target_lufs": -14.0 if has_vocal else -16.0,
        "limiter": True,
        "eq": "neutral" if has_vocal else "warm",
        "saturate": not has_vocal,
        "tail_pad_s": 1.5,
        "stems": "per_renderer_group",
        "vocal": ({"deess": True, "presence_db": 1.5, "reverb": "plate_short",
                   "level_offset_db": 1.0} if has_vocal else None),
    }


def _hint(track: dict, evals: list[dict]) -> str:
    if not evals:
        return ("没有声明支持该角色的渲染器；在 render/renderers.local.json "
                "增加一条能力声明，或先补一个适配器。")
    need = sorted({q["token"] for q in track.get("requirements", [])})
    return ("现有渲染器都兑现不了这些要求：" + "、".join(need) +
            "。按严重度处理：结构性 → 补渲染器/适配器；audible → 换引擎或接受降级。")


def match_plan(plan: dict, registry: list[dict] | None = None,
               policy: str = DEFAULT_POLICY, exclude: tuple = ()) -> dict:
    registry = registry if registry is not None else load_registry()
    track_results = []
    chosen: dict = {}
    for t in plan["tracks"]:
        res = match_track(t, registry, policy, exclude, chosen)
        if res["chosen"]:
            chosen[res["chosen"]["renderer"]] = chosen.get(res["chosen"]["renderer"], 0) + 1
        track_results.append(res)

    groups: dict = {}
    for res in track_results:
        if not res["chosen"]:
            continue
        rid = res["chosen"]["renderer"]
        g = groups.setdefault(rid, {"renderer": rid, "tracks": [], "status": "ok",
                                    "degradations": [], "warnings": []})
        g["tracks"].append(res["track"])
        if res["chosen"]["status"] == "degraded":
            g["status"] = "degraded"
        for d in res["chosen"]["degradations"]:
            g["degradations"].append({"track": res["track"], **d})

    reg_by_id = {r["id"]: r for r in registry}
    for rid, g in groups.items():
        r = reg_by_id[rid]
        g["name"] = r.get("name", rid)
        g["stage"] = (r.get("adapter") or {}).get("stage", "unknown")
        g["experimental"] = bool(r.get("experimental"))
        g["test_only"] = bool(r.get("test_only"))
        if g["experimental"]:
            g["warnings"].append("实验通道：输出不可直接当成品")
        if g["test_only"]:
            g["warnings"].append("测试合成器：只验证接口，不代表听感")
        g["command"] = (r.get("adapter") or {}).get("argv") or []

    blocked = [res for res in track_results if res["blocked"]]
    job = {
        "version": 1,
        "kind": "render-job",
        "policy": policy,
        "policy_desc": POLICIES.get(policy, POLICIES[DEFAULT_POLICY])["desc"],
        "source": plan.get("source"),
        "plan_digest": plan.get("digest"),
        "timeline": plan.get("timeline"),
        "status": "blocked" if blocked else (
            "degraded" if any(r["chosen"] and r["chosen"]["status"] == "degraded"
                              for r in track_results) else "ready"),
        "tracks": [{
            "track": res["track"],
            "role": res["role"],
            "instrument": res["instrument"],
            "renderer": res["chosen"]["renderer"] if res["chosen"] else None,
            "status": (res["chosen"]["status"] if res["chosen"] else "blocked"),
            "degradations": res["chosen"]["degradations"] if res["chosen"] else [],
            "reasons": (res["chosen"]["reasons"] if res["chosen"]
                        else [f"{c['renderer']}：{'；'.join(c['reasons']) or '不可用'}"
                              for c in res["candidates"][:3]]),
        } for res in track_results],
        "groups": list(groups.values()),
        "blocked": [{
            "track": res["track"],
            "role": res["role"],
            "instrument": res["instrument"],
            "requirements": [q for q in next(t for t in plan["tracks"]
                                             if t["id"] == res["track"])["requirements"]],
            "candidates": [{k: c[k] for k in ("renderer", "status", "reasons")}
                           for c in res["candidates"]],
            "hint": _hint(next(t for t in plan["tracks"] if t["id"] == res["track"]),
                          res["candidates"]),
        } for res in blocked],
        "master": master_profile(plan),
        "gates": GATES,
    }
    return job


# ══════════════════════════════════════════════════════════════════
# 5. 报告
# ══════════════════════════════════════════════════════════════════

_MARK = {"ok": "✅", "degraded": "⚠️", "blocked": "⛔"}


def report_markdown(plan: dict, job: dict) -> str:
    src = (plan.get("source") or {}).get("path") or "(未命名)"
    lines = [
        f"# 渲染方案报告 · {Path(src).stem}",
        "",
        f"- 曲谱：`{src}`",
        f"- 计划摘要：`{plan.get('digest')}`",
        f"- 策略：**{job['policy']}** — {job['policy_desc']}",
        f"- 时长：{plan['timeline']['duration_s']} s；"
        f"{plan['stats']['tracks']} 轨 / {plan['stats']['events']} 音 / "
        f"{plan['stats']['syllables']} 音节",
        f"- 结论：**{job['status']}**",
    ]
    n = 0

    def section(title: str) -> None:
        nonlocal n
        n += 1
        lines.extend(["", f"## {n} {title}", ""])

    section("逐轨分配")
    lines += ["| 轨 | 角色 | 乐器 | 事件 | 渲染器 | 状态 | 降级 |",
              "|---|---|---|---|---|---|---|"]
    stats = {t["id"]: t["stats"] for t in plan["tracks"]}
    for t in job["tracks"]:
        degr = "、".join(d["token"] for d in t["degradations"]) or "-"
        lines.append(f"| {t['track']} | {t['role']} | {t['instrument']} | "
                     f"{stats[t['track']]['events']} | {t['renderer'] or '—'} | "
                     f"{_MARK.get(t['status'], t['status'])} {t['status']} | {degr} |")

    if job["blocked"]:
        section("阻塞项（必须处理）")
        for b in job["blocked"]:
            lines.append(f"### {b['track']} · {b['instrument']}（{b['role']}）")
            lines.append("")
            lines.append("要求：")
            for q in b["requirements"]:
                lines.append(f"- `{q['token']}` · **{q['severity']}** — {q['detail']}")
            if b["candidates"]:
                lines.append("")
                lines.append("候选与原因：")
                for c in b["candidates"]:
                    why = "；".join(c["reasons"]) or "可用"
                    lines.append(f"- `{c['renderer']}` → {c['status']}：{why}")
            lines += ["", f"> {b['hint']}", ""]

    degr_all = [d for g in job["groups"] for d in g["degradations"]]
    if degr_all:
        section("降级清单（会被听见的差别）")
        lines += ["| 轨 | 要求 | 严重度 | 说明 |", "|---|---|---|---|"]
        for d in degr_all:
            lines.append(f"| {d['track']} | `{d['token']}` | {d['severity']} | {d['detail']} |")

    section("计划自检")
    issues = plan.get("issues") or []
    if not issues:
        lines.append("无异常。")
    else:
        for i in issues[:20]:
            lines.append(f"- `{i['level']}` **{i['code']}** — {i['detail']}")
        if len(issues) > 20:
            lines.append(f"- …另有 {len(issues) - 20} 条同类记录")

    m = job["master"]
    section("母带目标")
    lines += [f"- 场景：`{m['profile']}`；采样率 {m['sample_rate']} Hz / {m['channels']} ch",
              f"- 真峰值 ≤ {m['target_true_peak_dbfs']} dBFS；响度约 {m['target_lufs']} LUFS",
              f"- EQ `{m['eq']}`；饱和 {'开' if m['saturate'] else '关'}；"
              f"限幅 {'开' if m['limiter'] else '关'}",
              f"- 尾音余量 {m['tail_pad_s']} s；分轨粒度 `{m['stems']}`"]
    if m.get("vocal"):
        v = m["vocal"]
        lines.append(f"- 人声：去齿音 {v['deess']}；存在感 +{v['presence_db']} dB；"
                     f"混响 `{v['reverb']}`；电平 +{v['level_offset_db']} dB")

    section("验收门禁")
    lines += ["| 门禁 | 阶段 | 阻断 | 判据 |", "|---|---|---|---|"]
    for g in job["gates"]:
        lines.append(f"| `{g['id']}` | {g['stage']} | {'是' if g['blocking'] else '否'} | {g['check']} |")
    lines.append("")
    return "\n".join(lines)


__all__ = [
    "POLICIES", "DEFAULT_POLICY", "GATES", "tools_root", "builtin_renderers",
    "probe", "load_registry", "supports", "evaluate", "match_track",
    "match_plan", "master_profile", "report_markdown",
]
