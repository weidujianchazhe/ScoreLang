# -*- coding: utf-8 -*-
"""候选版本 / 晋升 / 回滚；不覆盖旧权重。"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import weights


class VersionStore:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.pointer = self.root / "CURRENT.json"

    def save_candidate(self, name: str, tensors: dict, config: dict) -> Path:
        d = self.root / name
        d.mkdir(parents=True, exist_ok=True)
        p = d / "perf_model.safetensors"
        weights.save_weights(p, tensors, config)
        (d / "meta.json").write_text(json.dumps(config, ensure_ascii=False, indent=1),
                                     encoding="utf-8")
        return p

    def promote(self, name: str) -> dict:
        d = self.root / name
        if not (d / "perf_model.safetensors").exists():
            raise FileNotFoundError(f"候选不存在：{name}")
        history = []
        if self.pointer.exists():
            old = json.loads(self.pointer.read_text(encoding="utf-8"))
            history = old.get("history", [])
            if old.get("current") and old["current"] != name:
                history.append(old["current"])
        data = {"current": name, "history": history[-20:]}
        self.pointer.write_text(json.dumps(data, ensure_ascii=False, indent=1),
                                encoding="utf-8")
        return data

    def current(self) -> str | None:
        if not self.pointer.exists():
            return None
        return json.loads(self.pointer.read_text(encoding="utf-8")).get("current")

    def rollback(self) -> str | None:
        if not self.pointer.exists():
            return None
        data = json.loads(self.pointer.read_text(encoding="utf-8"))
        hist = data.get("history", [])
        if not hist:
            return data.get("current")
        prev = hist.pop()
        data["current"] = prev
        data["history"] = hist
        self.pointer.write_text(json.dumps(data, ensure_ascii=False, indent=1),
                                encoding="utf-8")
        return prev
