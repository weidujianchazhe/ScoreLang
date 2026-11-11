# -*- coding: utf-8 -*-
"""S03 翻译层入口：谱子进，账本 / 缺口 / 读解出。

只读：不回写曲谱 / `.s02`，不产生分数，不做"哪一版更好"的判断。
四个产物各有一个读者：

| 产物 | 读者 | 内容 |
|---|---|---|
| `themes` | 机器 / 读解 | 主题档案（谁被记住、隔多远） |
| `ledger` | 机器 / 读解 | 承诺账本（开了哪些欠条、兑现了哪些） |
| `gaps` | 改曲的人或模型 | 缺口 + 三种改法 |
| `reading` | 人 / 文本大模型 | 整篇读解 markdown |
"""
from __future__ import annotations

import json
from pathlib import Path

import s02_api
import s03_gaps
import s03_ledger
import s03_read
import s03_themes


def translate(score, *, payload: dict | None = None, weights=None,
              name: str = "") -> dict:
    """跑完 S03：主题档案 → 账本 → 缺口 → 读解。"""
    if payload is None:
        payload = s02_api.build_payload(score, weights=weights)
    facts = payload["measures"]["facts"]

    themes = s03_themes.profile(score)
    ledger = s03_ledger.build(score, payload=payload, themes=themes)
    gaps = s03_gaps.build(
        themes=themes, ledger=ledger, facts=facts,
        violations=payload["measures"].get("violations") or [],
        ending=facts.get("ending") or {},
    )
    reading = s03_read.render(
        name=name, piece=facts["piece"], themes=themes, ledger=ledger,
        gaps=gaps["gaps"], sections=payload.get("sections") or [],
        violations=payload["measures"].get("violations") or [],
    )
    return {
        "name": name,
        "piece": facts["piece"],
        "moves": s03_read.moves(payload.get("sections") or [], themes),
        "themes": themes,
        "ledger": ledger,
        "gaps": gaps,
        "reading": reading,
    }


def write(out_dir, prefix: str, result: dict) -> dict:
    """落盘四件：themes / ledger / gaps（JSON）+ reading（md）。"""
    d = Path(out_dir)
    d.mkdir(parents=True, exist_ok=True)
    files = {}
    for key, suffix in (("themes", "themes.json"), ("ledger", "ledger.json"),
                        ("gaps", "gaps.json")):
        p = d / f"{prefix}.{suffix}"
        p.write_text(json.dumps(result[key], ensure_ascii=False, indent=2),
                     encoding="utf-8")
        files[key] = str(p)
    p = d / f"{prefix}.reading.md"
    p.write_text(result["reading"], encoding="utf-8")
    files["reading"] = str(p)
    return files
