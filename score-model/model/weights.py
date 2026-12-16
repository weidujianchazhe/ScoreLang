# -*- coding: utf-8 -*-
"""ScoreLang 权重格式：safetensors + JSON 配置。

文件名约定：
  weights/perf_model.safetensors
  weights/perf_model.config.json
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from safetensors.numpy import load_file, save_file

WEIGHT_FORMAT = "scorelang.weights.v1"
WEIGHT_VERSION = 1


def _config_path(path: Path) -> Path:
    return path.with_suffix(".config.json")


def save_weights(path, tensors: dict, config: dict) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    arrays = {}
    specs = {}
    for name, value in tensors.items():
        a = np.asarray(value, dtype=np.float32)
        arrays[name] = a
        specs[name] = {"shape": list(a.shape), "dtype": "float32"}
    save_file(arrays, str(path))
    cfg = {
        "format": WEIGHT_FORMAT,
        "version": WEIGHT_VERSION,
        **config,
        "tensors": specs,
    }
    _config_path(path).write_text(json.dumps(cfg, ensure_ascii=False, indent=1),
                                  encoding="utf-8")
    return path


def load_weights(path):
    path = Path(path)
    cfg_path = _config_path(path)
    if not cfg_path.exists():
        raise FileNotFoundError(f"缺少权重配置：{cfg_path}")
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    if cfg.get("format") != WEIGHT_FORMAT:
        raise ValueError(f"不是 ScoreLang 权重：{cfg.get('format')}")
    tensors = load_file(str(path))
    return tensors, cfg


def validate_weights(path) -> dict:
    tensors, cfg = load_weights(path)
    specs = cfg.get("tensors") or {}
    problems = []
    for name, spec in specs.items():
        if name not in tensors:
            problems.append(f"缺少张量 {name}")
            continue
        if list(tensors[name].shape) != list(spec.get("shape", [])):
            problems.append(f"{name} shape 不符")
    for name in tensors:
        if name not in specs:
            problems.append(f"未登记张量 {name}")
    return {"ok": not problems, "problems": problems, "config": cfg}


def validate_compatibility(path, expected: dict) -> dict:
    """expected 例：{"vocab_size": 150000, "tokenizer_version": "ms-token-2"}。"""
    _tensors, cfg = load_weights(path)
    problems = []
    for key, value in (expected or {}).items():
        if cfg.get(key) != value:
            problems.append(f"{key}: 期望 {value!r}，实际 {cfg.get(key)!r}")
    return {"ok": not problems, "problems": problems, "config": cfg}
