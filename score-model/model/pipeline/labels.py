# -*- coding: utf-8 -*-
"""标签治理：accepted / pending / rejected。"""
from __future__ import annotations

import json
from pathlib import Path

from records import Record


class LabelStore:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        for name in ("accepted", "pending", "rejected"):
            (self.root / f"{name}.jsonl").touch()

    def add(self, record: Record, status="pending") -> None:
        if status not in ("accepted", "pending", "rejected"):
            raise ValueError(f"未知标签状态：{status}")
        with (self.root / f"{status}.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record.to_dict(), ensure_ascii=False) + "\n")

    def load(self, status="accepted"):
        path = self.root / f"{status}.jsonl"
        return [Record.from_dict(json.loads(x)) for x in path.read_text(encoding="utf-8").splitlines()
                if x.strip()]

    def counts(self):
        return {s: len(self.load(s)) for s in ("accepted", "pending", "rejected")}
