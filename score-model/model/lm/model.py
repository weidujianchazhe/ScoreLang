# -*- coding: utf-8 -*-
"""B 阶段：tiny causal Transformer（需要 PyTorch）。

没有安装 torch 时，本模块仍可导入；`build_model` 会给出明确错误。
"""
from __future__ import annotations

from .config import LMConfig

try:  # 可选依赖
    import torch
    from torch import nn
except Exception:  # pragma: no cover
    torch = None
    nn = None


if torch is not None:
    class CausalLM(nn.Module):
        def __init__(self, cfg: LMConfig):
            super().__init__()
            self.cfg = cfg
            self.tok = nn.Embedding(cfg.vocab_size, cfg.d_model)
            self.pos = nn.Embedding(cfg.context, cfg.d_model)
            layer = nn.TransformerEncoderLayer(
                d_model=cfg.d_model, nhead=cfg.n_heads,
                dim_feedforward=cfg.d_model * 4, dropout=cfg.dropout,
                batch_first=True, norm_first=True)
            self.blocks = nn.TransformerEncoder(layer, num_layers=cfg.n_layers,
                                                enable_nested_tensor=False)
            self.ln = nn.LayerNorm(cfg.d_model)
            self.head = nn.Linear(cfg.d_model, cfg.vocab_size, bias=False)
            self._mask = None

        def forward(self, ids):
            b, t = ids.shape
            if t > self.cfg.context:
                raise ValueError(f"序列长度 {t} 超过 context {self.cfg.context}")
            pos = torch.arange(t, device=ids.device).unsqueeze(0).expand(b, t)
            x = self.tok(ids) + self.pos(pos)
            mask = torch.triu(torch.ones(t, t, device=ids.device, dtype=torch.bool), 1)
            x = self.blocks(x, mask=mask)
            return self.head(self.ln(x))

        def forward_last(self, ids):
            """只计算最后一个位置的 lm_head；与 forward(...)[:, -1, :] 数学等价。"""
            b, t = ids.shape
            if t > self.cfg.context:
                raise ValueError(f"序列长度 {t} 超过 context {self.cfg.context}")
            pos = torch.arange(t, device=ids.device).unsqueeze(0).expand(b, t)
            x = self.tok(ids) + self.pos(pos)
            mask = torch.triu(torch.ones(t, t, device=ids.device, dtype=torch.bool), 1)
            x = self.blocks(x, mask=mask)
            return self.head(self.ln(x[:, -1, :]))
else:
    class CausalLM:  # type: ignore[no-redef]
        def __init__(self, *args, **kwargs):
            raise RuntimeError("B 阶段需要 PyTorch：pip install torch")


def build_model(cfg: LMConfig):
    return CausalLM(cfg)
