# -*- coding: utf-8 -*-
"""B 阶段模型配置。"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class LMConfig:
    vocab_size: int
    d_model: int = 128
    n_heads: int = 4
    n_layers: int = 2
    context: int = 256
    dropout: float = 0.1
    lr: float = 3e-4
    batch_size: int = 8
    epochs: int = 1
    seed: int = 0

    def to_dict(self):
        return self.__dict__.copy()
