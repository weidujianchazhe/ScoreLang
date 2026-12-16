# -*- coding: utf-8 -*-
"""B 阶段数据：MS / S02 → token 序列 → 训练窗口。"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json
import sys

_ROOT = Path(__file__).resolve().parents[2]
for _p in (_ROOT, _ROOT / "model", _ROOT / "analysis",
           _ROOT / "score", _ROOT / "score" / "ms",
           _ROOT / "score" / "ms" / "_core", _ROOT / "score" / "perform",
           _ROOT / "score" / "render", _ROOT / "score" / "audio",
           _ROOT / "score" / "importers"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import tokenizer

_PARTS_CACHE = {}
_TECH_CACHE = {}


def _dataset_dir(path):
    p = Path(path).resolve()
    return p.parent.parent if p.parent.name == "ms" else None


def _parts_for(piece_id, dataset_dir=None):
    key = str(dataset_dir)
    if key not in _PARTS_CACHE:
        cache = {}
        if dataset_dir:
            pth = Path(dataset_dir) / "parts_metadata.jsonl"
            if pth.exists():
                for line in pth.read_text(encoding="utf-8").splitlines():
                    if not line.strip():
                        continue
                    row = json.loads(line)
                    cache.setdefault(row["piece_id"], []).append(row)
        _PARTS_CACHE[key] = cache
    return _PARTS_CACHE[key].get(piece_id, [])


def _techniques_for(piece_id, note, dataset_dir=None):
    p = Path(dataset_dir) / "techniques" / f"{piece_id}.jsonl" if dataset_dir else None
    if not p or not p.exists():
        return []
    key = (str(dataset_dir), piece_id)
    if key not in _TECH_CACHE:
        m = {}
        for line in p.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            e = json.loads(line)
            k = (e.get("part_id"), int(e.get("measure", 0)), e.get("pitch"))
            m.setdefault(k, set()).update(e.get("techniques") or [])
        _TECH_CACHE[key] = m
    k = (f"p{int(getattr(note, 'instrument_id', 1) or 1)}",
         int(getattr(note, "measure", 0)) + 1,
         tokenizer._spell(note))
    return sorted(_TECH_CACHE[key].get(k, set()))


@dataclass
class PieceTokens:
    piece_id: str
    tokens: list[str]


def _score_from_s02(path):
    import s02_io
    return s02_io.parse(Path(path).read_text(encoding="utf-8"))


def _score_from_md(path):
    # MS 写作层只在这里做“读取”，训练层不依赖它的运行时状态
    import ms_md
    import ms_to_s02
    doc = ms_md.load(path)
    score, _gaps = ms_to_s02.to_s02(doc, time_base_us=500_000)
    return score


def load_piece(path, *, hierarchical: bool = False):
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix == ".s02":
        score = _score_from_s02(p)
    elif suffix in (".md",):
        score = _score_from_md(p)
    else:
        raise ValueError(f"B 数据只接受 .md / .s02：{p}")
    dd = _dataset_dir(p)
    try:
        dd = _dataset_dir(p)
        score.parts = _parts_for(p.stem, dd)
        for note in list(getattr(score, "notes", []) or []):
            note.techniques = _techniques_for(p.stem, note, dd)
    except Exception:
        pass
    if hierarchical:
        from .long_data import split_score
        return [PieceTokens(x.segment_id, x.tokens)
                for x in split_score(score, p.stem, default_scope=("phrase" if dd and dd.name == "datasets_technique" else "work"),
                                     default_completeness=("fragment" if dd and dd.name == "datasets_technique" else "complete"),
                                     default_end_reason=("segment" if dd and dd.name == "datasets_technique" else "complete"))]
    return PieceTokens(p.stem, tokenizer.tokenize(
        score, include_conditions=True,
        scope=("phrase" if dd and dd.name == "datasets_technique" else "work"),
        completeness=("fragment" if dd and dd.name == "datasets_technique" else "complete"),
        end_reason=("segment" if dd and dd.name == "datasets_technique" else "complete")))


def load_pieces(paths, *, hierarchical: bool = False):
    out = []
    for p in paths:
        got = load_piece(p, hierarchical=hierarchical)
        out.extend(got if isinstance(got, list) else [got])
    return out


def windows(tokens: list[str], *, context: int, stride: int = 1):
    """返回 (input_tokens, next_token) 窗口；不含 padding。"""
    if context < 1:
        raise ValueError("context 必须 >= 1")
    out = []
    for i in range(0, max(0, len(tokens) - context), max(1, stride)):
        out.append((tokens[i:i + context], tokens[i + context]))
    return out


def split_pieces(pieces, *, ratios=(0.8, 0.1, 0.1), seed: int = 0):
    import hashlib
    def bucket(pid):
        h = hashlib.sha256(f"{seed}:{pid}".encode()).hexdigest()
        return int(h[:12], 16) / float(16 ** 12)
    train, valid, test = [], [], []
    for p in pieces:
        b = bucket(p.piece_id)
        if b < ratios[0]:
            train.append(p)
        elif b < ratios[0] + ratios[1]:
            valid.append(p)
        else:
            test.append(p)
    return {"train": train, "valid": valid, "test": test}
