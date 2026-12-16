# -*- coding: utf-8 -*-
"""让大模型给风格簇命名：证据构造、JSON 校验、回退。"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

import numpy as np

from .naming import candidate_name


@dataclass
class ClusterEvidence:
    cluster_id: str
    centroid: np.ndarray
    feature_names: list
    representatives: list = field(default_factory=list)
    stats: dict = field(default_factory=dict)

    def to_dict(self):
        c = np.asarray(self.centroid, dtype=float).reshape(-1)
        z = [(self.feature_names[i] if i < len(self.feature_names) else f"f{i}", float(v))
             for i, v in enumerate(c)]
        z.sort(key=lambda x: abs(x[1]), reverse=True)
        return {
            "cluster_id": self.cluster_id,
            "top_features": z[:8],
            "representatives": self.representatives[:8],
            "stats": self.stats,
        }


def build_prompt(evidences, *, version="v0"):
    payload = [e.to_dict() for e in evidences]
    return f"""你是音乐风格分类助手。下面是聚类算法产生的风格簇，不是人工标签。
请只根据给出的证据命名，不要编造不存在的特征或曲目。

版本：{version}
要求：
1. 每个 cluster_id 给一个短名称（4-12 字）；
2. 给 0-3 个别名；
3. 给一句描述；
4. 给 confidence 0..1；
5. evidence 只能引用 top_features / representatives 中的内容；
6. 无法判断时 name 用 "未命名簇"，confidence 低于 0.5。

只输出 JSON 数组，格式：
[{{"cluster_id":"c0","name":"...","aliases":["..."],"description":"...","confidence":0.8,"evidence":["..."]}}]

证据：
{json.dumps(payload, ensure_ascii=False, indent=1)}
"""


def _extract_json(text):
    m = re.search(r"\[.*\]", text, re.S)
    if not m:
        raise ValueError("没有 JSON 数组")
    return json.loads(m.group(0))


def validate_result(result, evidences) -> list:
    ids = {e.cluster_id for e in evidences}
    out = []
    for row in result:
        cid = str(row.get("cluster_id", ""))
        if cid not in ids:
            continue
        name = str(row.get("name") or "").strip()
        if not name:
            continue
        conf = float(row.get("confidence", 0.0))
        out.append({
            "cluster_id": cid,
            "name": name,
            "aliases": [str(x) for x in (row.get("aliases") or [])][:3],
            "description": str(row.get("description") or ""),
            "confidence": max(0.0, min(1.0, conf)),
            "evidence": list(row.get("evidence") or []),
        })
    return out


def fallback_names(evidences):
    return [{"cluster_id": e.cluster_id,
             "name": candidate_name(e.centroid, e.feature_names),
             "aliases": [], "description": "", "confidence": 0.2,
             "evidence": []} for e in evidences]


class LLMNamer:
    """call_llm(prompt) -> text；不绑定具体厂商。"""
    def __init__(self, call_llm, *, version="v0"):
        self.call_llm = call_llm
        self.version = version

    def name(self, evidences):
        prompt = build_prompt(evidences, version=self.version)
        try:
            text = self.call_llm(prompt)
            result = validate_result(_extract_json(text), evidences)
            if result:
                return result
        except Exception:
            pass
        return fallback_names(evidences)

    def apply(self, taxonomy, evidences):
        for row in self.name(evidences):
            taxonomy.associate(row["cluster_id"], row["name"], aliases=row["aliases"])
        return taxonomy
