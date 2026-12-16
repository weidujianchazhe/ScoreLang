# -*- coding: utf-8 -*-
"""参照比较（s02 compare）：不给分，只给分位；比的是"同名数值"，不是质量分。"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parent.parent
for _p in (ROOT, ROOT / "score", ROOT / "score" / "ms",
           ROOT / "score" / "ms" / "_core", ROOT / "score" / "perform",
           ROOT / "score" / "render", ROOT / "score" / "audio",
           ROOT / "score" / "importers", ROOT / "score" / "tools",
           ROOT / "analysis", ROOT / "score" / "scripts"):
    if str(_p) not in _sys.path:
        _sys.path.insert(0, str(_p))

import s02_compare as C

R = []


def check(name, cond, detail=""):
    R.append((name, bool(cond), detail))


def ref(name, **values):
    return {"name": name, "values": values}


refs = [ref("r1", density_mean=3.0), ref("r2", density_mean=5.0),
        ref("r3", density_mean=7.0), ref("r4", density_mean=9.0)]
res = C.compare({"density_mean": 6.0}, refs)
row = res["values"]["density_mean"]

check("R1 分位计算正确（6 落在 3/5/7/9 的中位附近）",
      45 <= row["percentile"] <= 55, str(row))
check("R2 给出参照分位 p25/p50/p75",
      row["ref"]["p50"] == 6.0 and row["ref"]["p25"] == 4.5, str(row["ref"]))
check("R3 参照数量记录", res["ref_count"] == 4, str(res["ref_count"]))
check("R4 每项带单位", row["unit"] == "音/小节", str(row["unit"]))

low = C.compare({"density_mean": 1.0}, refs)["values"]["density_mean"]
high = C.compare({"density_mean": 99.0}, refs)["values"]["density_mean"]
check("R5 最低值分位 0%", low["percentile"] == 0.0, str(low["percentile"]))
check("R6 最高值分位 100%", high["percentile"] == 100.0, str(high["percentile"]))

missing = C.compare({"density_mean": None, "voice_count_mean": 3.0}, refs)["values"]
check("R7 本曲缺该项 → 分位 None", missing["density_mean"]["percentile"] is None,
      str(missing["density_mean"]))
check("R8 参照缺该项 → 也 None", missing["voice_count_mean"]["percentile"] is None,
      str(missing["voice_count_mean"]))

partial = C.compare({"density_mean": 6.0},
                    [ref("a", density_mean=4.0), ref("b", density_mean=None),
                     ref("c", density_mean=8.0)])
check("R9 参照缺值不计入分母", partial["values"]["density_mean"]["n"] == 2,
      str(partial["values"]["density_mean"]))

text = C.to_text(C.compare({"density_mean": 6.0}, refs))
check("R10 文本含分位、参照区间与单位",
      "%" in text and "p25" in text and "density_mean" in text and "音/小节" in text,
      text[:160])
check("R11 明确声明只给位置不给分",
      "分位" in res["note"] and "不做判断" in res["note"], res["note"])

check("R12 结果里没有总分/排序字段",
      not any(k in res for k in ("score", "overall", "metrics", "ranking")),
      str(list(res.keys())))

fail = [r for r in R if not r[1]]
for name, ok_, detail in R:
    if not ok_:
        print(f"[FAIL] {name}  {detail}")
print("=" * 52)
print(f"共 {len(R)} 项：通过 {len(R) - len(fail)}，失败 {len(fail)}")
raise SystemExit(0 if not fail else 1)
