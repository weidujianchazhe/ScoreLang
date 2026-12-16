# -*- coding: utf-8 -*-
"""自适应匹配：新聚类结果对旧分类学做名称/别名迁移。"""
from __future__ import annotations

import numpy as np

from .taxonomy import Taxonomy, match_clusters


class AdaptiveTaxonomy:
    def __init__(self, old: Taxonomy):
        self.old = old
        self.new = None
        self.mapping = {}

    def fit(self, new_centroids: dict, *, version=None, threshold=0.5):
        self.mapping = match_clusters(self.old, new_centroids, threshold=threshold)
        self.new = Taxonomy(version or (self.old.version + "+"))
        for nid, c in new_centroids.items():
            self.new.add(nid, c)
        for oid, nid in self.mapping.items():
            oc = self.old.clusters[oid]
            self.new.associate(nid, oc.name or self.old.names.name(oid),
                               aliases=[oid] + self.old.names.aliases(oid))
        return self.new

    def assign(self, x, centers):
        x = np.asarray(x, dtype=np.float64)
        c = np.asarray(centers, dtype=np.float64)
        d = ((x[:, None, :] - c[None, :, :]) ** 2).sum(2)
        return d.argmin(1)
