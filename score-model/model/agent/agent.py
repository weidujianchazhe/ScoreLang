# -*- coding: utf-8 -*-
"""完整 Agent：能写（可选生成器）、能评、能复制。"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

import experts as E
import gate as G
import routing as RT
from .critic import LinearCritic


@dataclass
class AgentConfig:
    name: str
    feature_dim: int
    n_experts: int = 4
    top_k: int = 2
    seed: int = 0


class MusicAgent:
    def __init__(self, cfg: AgentConfig, *, generator=None, critic=None):
        self.cfg = cfg
        self.generator = generator
        self.critic = critic or LinearCritic(np.zeros(cfg.feature_dim, dtype=np.float32), 0.0,
                                             np.zeros(cfg.feature_dim), np.ones(cfg.feature_dim))
        self.experts = E.ExpertRegistry()
        for i in range(cfg.n_experts):
            self.experts.add(i, E.ExpertAdapter.create(
                f"{cfg.name}.expert{i}", cfg.feature_dim, 1, seed=cfg.seed + i))
        self.gate = G.SparseGate(cfg.n_experts, cfg.feature_dim, top_k=cfg.top_k, seed=cfg.seed)
        self.router = RT.PrototypeRouter(self.gate)

    def write(self, spec=None, *args, **kwargs):
        if self.generator is None:
            raise RuntimeError(f"{self.cfg.name} 没有生成器")
        if spec is not None and hasattr(spec, "condition_tokens"):
            return self.generator.generate(spec.condition_tokens(), **kwargs)
        return self.generator.generate(*args, **kwargs)

    def score(self, features):
        return float(np.asarray(self.critic.predict(np.asarray(features, dtype=np.float64))).reshape(-1)[0])

    def critique(self, candidates):
        out = []
        for c in candidates:
            x = c.features if hasattr(c, "features") else c
            out.append(self.score(x))
        return out

    def evaluate_external(self, candidates):
        return self.critique(candidates)

    def update_critic(self, X, y, *, alpha: float = 1.0):
        self.critic.fit(X, y, alpha=alpha)
        return self

    def state_dict(self):
        out = {}
        if self.critic.coef is not None:
            out["critic.coef"] = self.critic.coef
            out["critic.intercept"] = np.array([self.critic.intercept], dtype=np.float32)
            out["critic.mean"] = self.critic.mean.astype(np.float32)
            out["critic.std"] = self.critic.std.astype(np.float32)
        out.update(self.experts.state_dict())
        return out

    def load_state(self, tensors):
        """从 safetensors 载入；只用于 agent_skeleton 或训练后的同名结构。"""
        if "critic.coef" in tensors:
            self.critic.coef = np.asarray(tensors["critic.coef"], dtype=np.float32)
            self.critic.intercept = float(np.asarray(tensors["critic.intercept"]).reshape(-1)[0])
            self.critic.mean = np.asarray(tensors["critic.mean"], dtype=np.float64)
            self.critic.std = np.asarray(tensors["critic.std"], dtype=np.float64)
        for i in range(self.cfg.n_experts):
            w = tensors.get(f"{self.cfg.name}.expert{i}.W")
            b = tensors.get(f"{self.cfg.name}.expert{i}.b")
            if w is not None and b is not None:
                self.experts.get(i).W = np.asarray(w, dtype=np.float32)
                self.experts.get(i).b = np.asarray(b, dtype=np.float32)
        return self

    def expert_score(self, features):
        """混合专家头，保留给风格/编制条件；当前与 critic 分开。"""
        x = np.asarray(features, dtype=np.float32)
        d = self.router.decide(x)
        return float(self.experts.mixture(x, d.active_experts, d.weights).reshape(-1)[0])

    def clone(self, name: str | None = None, generator=None):
        cfg = AgentConfig(name or (self.cfg.name + "_copy"), self.cfg.feature_dim,
                          self.cfg.n_experts, self.cfg.top_k, self.cfg.seed + 1)
        a = MusicAgent(cfg, generator=generator, critic=self.critic.clone())
        for i in range(cfg.n_experts):
            src = self.experts.get(i)
            a.experts.get(i).W = src.W.copy()
            a.experts.get(i).b = src.b.copy()
        return a

    @classmethod
    def from_feature_checkpoint(cls, path, cfg: AgentConfig, *, generator=None):
        """把 C 的 feature_ridge 权重接到 Agent 的 critic 头。"""
        import weights
        tensors, _ = weights.load_weights(path)
        return cls(cfg, generator=generator, critic=LinearCritic.from_state(tensors))
