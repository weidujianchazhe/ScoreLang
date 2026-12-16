# -*- coding: utf-8 -*-
"""分类学：版本、质心、别名、旧簇到新簇的自动匹配。"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .naming import NamingTable


@dataclass
class Cluster:
    id: str
    centroid: np.ndarray
    name: str = ""
    aliases: list = field(default_factory=list)


class Taxonomy:
    def __init__(self, version="v0"):
        self.version = str(version)
        self.clusters: dict[str, Cluster] = {}
        self.names = NamingTable()

    def add(self, cid, centroid, *, name=""):
        self.clusters[str(cid)] = Cluster(str(cid), np.asarray(centroid, dtype=np.float32), name)
        if name:
            self.names.set(cid, name)
        return self

    def associate(self, cid, name, *, aliases=()):
        self.names.set(cid, name, aliases=aliases)
        if str(cid) in self.clusters:
            self.clusters[str(cid)].name = name
            self.clusters[str(cid)].aliases = list(aliases)

    def save(self, path):
        data = {"version": self.version,
                "clusters": [{"id": c.id, "centroid": c.centroid.tolist(),
                              "name": c.name, "aliases": c.aliases}
                             for c in self.clusters.values()]}
        Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")

    @classmethod
    def load(cls, path):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        t = cls(data["version"])
        for c in data["clusters"]:
            t.add(c["id"], c["centroid"], name=c.get("name", ""))
            t.associate(c["id"], c.get("name", c["id"]), aliases=c.get("aliases", []))
        return t


def cosine(a, b):
    a = np.asarray(a, dtype=np.float64)
    b = np.asarray(b, dtype=np.float64)
    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    return float(a @ b / (na * nb)) if na and nb else 0.0


def match_clusters(old: Taxonomy, new_centroids: dict, *, threshold=0.5):
    """旧簇 → 新簇的贪心匹配；未匹配的新簇保留新 ID。"""
    new_ids = list(new_centroids)
    used = set()
    mapping = {}
    # 高相似优先
    pairs = []
    for oid, oc in old.clusters.items():
        for nid in new_ids:
            pairs.append((cosine(oc.centroid, new_centroids[nid]), oid, nid))
    for score, oid, nid in sorted(pairs, reverse=True):
        if score < threshold or oid in mapping or nid in used:
            continue
        mapping[oid] = nid
        used.add(nid)
    return mapping
