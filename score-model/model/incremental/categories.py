# -*- coding: utf-8 -*-
"""增量学习的分类注册表：风格/难度/来源是稳定类别。"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Category:
    id: str
    kind: str          # style / difficulty / source
    name: str = ""
    parent: str | None = None


class CategoryRegistry:
    def __init__(self):
        self._items: dict[str, Category] = {}

    def add(self, category: Category) -> Category:
        if category.id in self._items:
            raise ValueError(f"类别已存在：{category.id}")
        if category.parent and category.parent not in self._items:
            raise ValueError(f"父类别不存在：{category.parent}")
        self._items[category.id] = category
        return category

    def get(self, cid: str) -> Category:
        if cid not in self._items:
            raise KeyError(f"未知类别：{cid}")
        return self._items[cid]

    def all(self, kind: str | None = None) -> list[Category]:
        vals = list(self._items.values())
        return [c for c in vals if kind is None or c.kind == kind]

    def __len__(self):
        return len(self._items)
