# -*- coding: utf-8 -*-
"""复合权重 manifest：多模块版本与路径。"""
from __future__ import annotations

import json
from pathlib import Path

from .versions import MODEL_MANIFEST_VERSION, version_block


class ModelManifest:
    def __init__(self, data: dict):
        self.data = data

    @classmethod
    def new(cls, *, modules: dict, **extra):
        return cls({
            "format": MODEL_MANIFEST_VERSION,
            **version_block(),
            "modules": dict(modules),
            **extra,
        })

    def save(self, path):
        Path(path).write_text(json.dumps(self.data, ensure_ascii=False, indent=1),
                              encoding="utf-8")
        return path

    @classmethod
    def load(cls, path):
        return cls(json.loads(Path(path).read_text(encoding="utf-8")))

    def validate_paths(self, root):
        root = Path(root)
        missing = [p for p in self.data.get("modules", {}).values()
                   if not (root / p).exists()]
        return {"ok": not missing, "missing": missing, "data": self.data}
