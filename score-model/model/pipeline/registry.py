# -*- coding: utf-8 -*-
"""实验注册表：配置/数据清单/指标/权重路径。"""
from __future__ import annotations

import json
import time
from pathlib import Path


class RunRegistry:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def start(self, *, config: dict, data_manifest: dict | None = None) -> str:
        rid = "run-" + time.strftime("%Y%m%d-%H%M%S")
        d = self.root / rid
        d.mkdir(parents=True, exist_ok=False)
        (d / "config.json").write_text(json.dumps(config, ensure_ascii=False, indent=1),
                                       encoding="utf-8")
        (d / "data_manifest.json").write_text(
            json.dumps(data_manifest or {}, ensure_ascii=False, indent=1), encoding="utf-8")
        (d / "metrics.json").write_text("{}", encoding="utf-8")
        return rid

    def finish(self, rid: str, metrics: dict, *, notes: str = "") -> Path:
        d = self.root / rid
        (d / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=1),
                                        encoding="utf-8")
        if notes:
            (d / "notes.md").write_text(notes, encoding="utf-8")
        return d

    def list(self):
        return sorted(p.name for p in self.root.iterdir() if p.is_dir())

    def read(self, rid: str) -> dict:
        d = self.root / rid
        return {
            "config": json.loads((d / "config.json").read_text(encoding="utf-8")),
            "metrics": json.loads((d / "metrics.json").read_text(encoding="utf-8")),
            "manifest": json.loads((d / "data_manifest.json").read_text(encoding="utf-8")),
            "path": str(d),
        }
