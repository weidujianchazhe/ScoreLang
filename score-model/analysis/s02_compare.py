# -*- coding: utf-8 -*-
"""S02 参照比较：不给分，只给"这个数在参照集里排第几（分位数）"。

原则：S02 是测量层，产出的是**同一口径的数值**。跨曲比较只做一件事——
把本曲的某个数放进参照集，看它的百分位，以及参照集的 p25/p50/p75。
不做加权、不做总分、不排序"哪首更好"（那是审美判断，属于 `s02_taste`）。

用法：
    mscli s02 compare 曲.md --refs <参照目录>     # 目录里放 .md / .s02
    mscli s02 compare 曲.md --batch ref-classical # 或用 library 里已有的批次
"""
from __future__ import annotations

import json
from pathlib import Path

import s02_api
import s02_measures

# 可比较的量：路径 → (显示名, 单位)。只收"有明确单位、跨曲同口径"的数。
COMPARABLE = {
    "density_mean": (("density", "mean"), "音/小节"),
    "density_cv": (("density", "cv"), "比例"),
    "density_range": (("density", "range"), "音"),
    "verbatim_bar_ratio": (("repetition", "verbatim_bar_ratio"), "比例"),
    "max_verbatim_bars": (("repetition", "max_verbatim_bars"), "小节"),
    "theme_statements": (("repetition", "theme_statements"), "遍"),
    "transposed_pairs": (("repetition", "transposed_pair_count"), "对"),
    "voice_count_mean": (("texture", "voice_count_mean"), "层"),
    "polyphony_max": (("texture", "polyphony_max"), "声"),
    "top_line_share": (("texture", "top_line_share"), "比例"),
    "unison_doubling": (("texture", "unison_doubling"), "次"),
    "octave_doubling": (("texture", "octave_doubling"), "次"),
    "layer_count": (("register", "layer_count"), "层"),
    "register_gap_count": (("register", "gap_count"), "处"),
    "onset_gap_median": (("rhythm", "onset_gap_median"), "拍"),
    "syncopation_ratio": (("rhythm", "syncopation_ratio"), "比例"),
    "harmonic_rhythm_beats": (("rhythm", "harmonic_rhythm_beats"), "拍/和声"),
    "rest_ratio": (("rhythm", "rest_ratio"), "比例"),
    "section_length_cv": (("sections", "length_cv"), "比例"),
    "tension_peak_at": (("sections", "tension_peak_at"), "0–1 位置"),
    "curves_points": (("curves", "by_param"), "点"),
    "actions_per_note": (("performance", "actions_per_note"), "次/音"),
    "velocity_std": (("performance", "velocity", "std"), "‰"),
    "ending_stagger": (("ending", "stagger_ratio"), "比例"),
    # 这两项在 flat() 里单独算（嵌套/汇总），路径只是占位
    "pedal_coverage": (("performance", "pedals"), "比例"),
    "violations": (("violations",), "处"),
}


def _get(d, path):
    cur = d
    for k in path:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(k)
    return cur


def flat(measures: dict) -> dict:
    """从测量表里取出一组同口径的数（其余的是结构、明细，不参与跨曲比较）。"""
    facts = (measures or {}).get("facts") or {}
    out = {}
    for name, (path, _unit) in COMPARABLE.items():
        v = _get(facts, path)
        if name == "curves_points":
            v = sum(x.get("points", 0) for x in (v or {}).values()) if isinstance(v, dict) else None
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            out[name] = round(float(v), 3)
    ped = (_get(facts, ("performance", "pedals")) or {})
    if isinstance(ped, dict) and ped:
        cov = [p.get("coverage_ratio") for p in ped.values() if p.get("coverage_ratio") is not None]
        if cov:
            out["pedal_coverage"] = round(max(cov), 3)
    out["violations"] = sum((measures or {}).get("violation_counts", {}).values())
    return out


def _score_of(p: Path):
    if p.suffix == ".s02":
        import s02_io
        return s02_io.parse(p.read_text(encoding="utf-8"))
    import ms_io
    from ms_to_s02 import to_s02
    score, _ = to_s02(ms_io.load(p), time_base_us=500_000)
    return score


def refs_from_dir(dir_path) -> list:
    """参照目录里的 .md / .s02 → [{name, values}]。"""
    out = []
    for p in sorted(Path(dir_path).glob("*.s02")) + sorted(Path(dir_path).glob("*.md")):
        try:
            out.append({"name": p.stem, "values": flat(s02_measures.describe(_score_of(p)))})
        except Exception as e:  # noqa: BLE001
            out.append({"name": p.stem, "error": str(e)[:80]})
    return out


def refs_from_batch(batch_dir) -> list:
    """从 library/batches/<tag>/index.json 反查每个 run 的 analysis.json（新格式带 measures）。"""
    idx = json.loads((Path(batch_dir) / "index.json").read_text(encoding="utf-8"))
    out = []
    for r in idx.get("runs", []):
        run_dir = Path(r["run_dir"])
        try:
            payload = json.loads((run_dir / "analysis.json").read_text(encoding="utf-8"))
            m = payload.get("measures")
            if not m:
                raise KeyError("analysis.json 没有 measures（旧版只有 quality，需重跑）")
            out.append({"name": r.get("source") or run_dir.name, "values": flat(m)})
        except Exception as e:  # noqa: BLE001
            out.append({"name": run_dir.name, "error": str(e)[:80]})
    return out


def _pct(vals: list, q: float) -> float:
    if not vals:
        return 0.0
    vs = sorted(vals)
    k = (len(vs) - 1) * q
    lo, hi = int(k), min(len(vs) - 1, int(k) + 1)
    frac = k - lo
    return round(vs[lo] * (1 - frac) + vs[hi] * frac, 3)


def compare(piece_values: dict, refs: list) -> dict:
    """每个量：本曲值 + 参照集分位（0–100）+ p25/p50/p75。不合成任何总分。"""
    rows = {}
    for name, (_path, unit) in COMPARABLE.items():
        mine = piece_values.get(name)
        vals = [r["values"].get(name) for r in refs
                if isinstance(r.get("values"), dict) and r["values"].get(name) is not None]
        if mine is None or not vals:
            rows[name] = {"value": mine, "unit": unit, "percentile": None, "n": len(vals)}
            continue
        below = sum(1 for v in vals if v < mine)
        equal = sum(1 for v in vals if v == mine)
        rows[name] = {
            "value": mine, "unit": unit,
            "percentile": round(100.0 * (below + 0.5 * equal) / len(vals), 0),
            "n": len(vals),
            "ref": {"p25": _pct(vals, 0.25), "p50": _pct(vals, 0.50),
                    "p75": _pct(vals, 0.75), "min": round(min(vals), 3),
                    "max": round(max(vals), 3)},
        }
    return {"values": rows, "ref_count": len(refs),
            "note": ("分位数只说明「在参照集里排第几」。哪边更好取决于作品意图，"
                     "S02 不做判断；要评判好听请用 `s02 taste`（人类偏好层）。")}


def to_text(res: dict) -> str:
    lines = [f"参照集 {res['ref_count']} 首；分位 = 本曲在该量上的位置（0–100%），不是得分", "",
             "量                     本曲       分位    参照 p25 / p50 / p75      单位"]
    for name, row in res["values"].items():
        if row["value"] is None:
            continue
        v = f"{row['value']:g}"
        p = "—" if row["percentile"] is None else f"{row['percentile']:.0f}%"
        ref = ("—" if not row.get("ref") else
               f"{row['ref']['p25']:g} / {row['ref']['p50']:g} / {row['ref']['p75']:g}")
        lines.append(f"  {name:20s} {v:>9s} {p:>7s}   {ref:24s}  {row['unit']}")
    lines += ["", res["note"]]
    return "\n".join(lines)
