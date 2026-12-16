# -*- coding: utf-8 -*-
"""训练/增量记录：统一 JSONL 契约。"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Record:
    key: str
    category: str
    features: list
    target: float | None = None
    good: bool = True
    weight: float = 1.0
    categories: dict | None = None
    source: str = "human"
    confidence: float = 1.0

    def to_dict(self) -> dict:
        return {
            "key": self.key, "category": self.category,
            "features": list(self.features), "target": self.target,
            "good": self.good, "weight": self.weight,
            "categories": self.categories, "source": self.source,
            "confidence": self.confidence,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Record":
        return cls(
            key=str(d["key"]), category=str(d["category"]),
            features=[float(x) for x in d["features"]],
            target=None if d.get("target") is None else float(d["target"]),
            good=bool(d.get("good", True)), weight=float(d.get("weight", 1.0)),
            categories=d.get("categories"), source=str(d.get("source", "human")),
            confidence=float(d.get("confidence", 1.0)),
        )


def load_jsonl(path) -> list[Record]:
    out = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            out.append(Record.from_dict(json.loads(line)))
    return out


def save_jsonl(path, records: list[Record]) -> None:
    Path(path).write_text(
        "\n".join(json.dumps(r.to_dict(), ensure_ascii=False) for r in records) + "\n",
        encoding="utf-8")


def validate_records(records: list[Record]) -> list[str]:
    problems = []
    dims = {len(r.features) for r in records}
    if len(dims) > 1:
        problems.append(f"特征维度不一致：{sorted(dims)}")
    keys = [r.key for r in records]
    if len(keys) != len(set(keys)):
        problems.append("key 重复")
    for r in records:
        if r.good and r.target is None:
            problems.append(f"{r.key}: 好样本缺少 target")
        if not (0 <= r.confidence <= 1):
            problems.append(f"{r.key}: confidence 越界")
    return problems
