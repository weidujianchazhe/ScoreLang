# -*- coding: utf-8 -*-
"""簇命名与别名；命名是候选，不是语义真值。"""
from __future__ import annotations

import numpy as np


def candidate_name(centroid, feature_names, *, top=3) -> str:
    c = np.asarray(centroid, dtype=np.float64)
    if len(c) != len(feature_names):
        return "cluster"
    order = np.argsort(-np.abs(c))[:top]
    parts = []
    for i in order:
        sign = "+" if c[i] >= 0 else "-"
        parts.append(f"{feature_names[i]}{sign}")
    return " / ".join(parts)


class NamingTable:
    def __init__(self):
        self._names = {}
        self._aliases = {}

    def set(self, cluster_id, name, *, aliases=()):
        cid = str(cluster_id)
        self._names[cid] = str(name)
        self._aliases.setdefault(cid, set()).update(map(str, aliases))

    def name(self, cluster_id):
        return self._names.get(str(cluster_id), str(cluster_id))

    def aliases(self, cluster_id):
        return sorted(self._aliases.get(str(cluster_id), set()))

    def resolve(self, text):
        text = str(text)
        for cid, name in self._names.items():
            if text == name or text == cid or text in self._aliases.get(cid, set()):
                return cid
        return None
