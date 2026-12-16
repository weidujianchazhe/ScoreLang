# -*- coding: utf-8 -*-
"""Agent A 的显式构建入口。"""
from __future__ import annotations

from .runtime import load_agents


def build_a(*, with_generator: bool = False):
    return load_agents(with_generator=with_generator)["A"]
