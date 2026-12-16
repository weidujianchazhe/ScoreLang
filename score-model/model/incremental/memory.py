# -*- coding: utf-8 -*-
"""样本记忆：保留好样本，单独存坏样本供纠正；支持混合风格。"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass
class Exemplar:
    key: str
    category: str
    features: np.ndarray
    target: float | None = None
    good: bool = True
    weight: float = 1.0
    # 混合风格：{"style:classical": 0.6, "style:jazz": 0.4}
    categories: dict[str, float] | None = None

    def weights(self) -> dict[str, float]:
        if self.categories:
            raw = {k: max(0.0, float(v)) for k, v in self.categories.items()}
            s = sum(raw.values())
            if s > 0:
                return {k: v / s for k, v in raw.items()}
        return {self.category: 1.0}


class ExemplarMemory:
    """每类容量固定；好样本默认受保护，坏样本只进入纠正池。"""
    def __init__(self, *, per_category: int = 64):
        self.per_category = int(per_category)
        self._good: dict[str, list[Exemplar]] = {}
        self._bad: dict[str, list[Exemplar]] = {}

    def add(self, ex: Exemplar) -> None:
        for cid, w in ex.weights().items():
            pool = self._good if ex.good else self._bad
            arr = pool.setdefault(cid, [])
            # 同一 key 在同类只留一份；权重取最大
            old = next((e for e in arr if e.key == ex.key), None)
            if old is not None:
                old.weight = max(old.weight, ex.weight * w)
                continue
            cp = Exemplar(ex.key, cid, ex.features, ex.target, ex.good,
                          ex.weight * w, {cid: 1.0})
            arr.append(cp)
            if len(arr) > self.per_category:
                arr.sort(key=lambda e: (e.weight, e.key), reverse=True)
                del arr[self.per_category:]

    def good(self, category: str) -> list[Exemplar]:
        return list(self._good.get(category, []))

    def bad(self, category: str) -> list[Exemplar]:
        return list(self._bad.get(category, []))

    def sample(self, category: str, n: int, *, include_bad: bool = True) -> list[Exemplar]:
        out = list(self._good.get(category, []))
        if include_bad:
            out += list(self._bad.get(category, []))
        out.sort(key=lambda e: (e.good, e.weight), reverse=True)
        return out[:max(0, int(n))]

    def protected_keys(self) -> set[str]:
        return {e.key for arr in self._good.values() for e in arr}

    def counts(self) -> dict:
        return {
            "good": {k: len(v) for k, v in self._good.items()},
            "bad": {k: len(v) for k, v in self._bad.items()},
        }
