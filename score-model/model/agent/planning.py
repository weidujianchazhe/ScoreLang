# -*- coding: utf-8 -*-
"""分层规划：Work → Movement → Section；只做确定性规划，不假装已训练。"""
from __future__ import annotations

from dataclasses import dataclass, field

from schema.hierarchy import duration_bucket, hierarchy_tokens


@dataclass
class SectionSpec:
    index: int
    start_bar: int
    end_bar: int
    role: str = "section"


@dataclass
class MovementSpec:
    index: int
    count: int
    start_bar: int
    end_bar: int
    sections: list[SectionSpec] = field(default_factory=list)


@dataclass
class WorkPlan:
    work_id: str
    total_seconds: float
    total_bars: int
    movements: list[MovementSpec] = field(default_factory=list)

    @property
    def bucket(self):
        return duration_bucket(self.total_seconds)

    def tokens(self):
        return hierarchy_tokens(self, None, None, 0.0)


class WorkPlanner:
    """规则规划器；后续可用训练好的 planner 替换接口。"""

    def __init__(self, *, sections_per_movement=4, target_movement_minutes=8):
        self.sections_per_movement = max(1, int(sections_per_movement))
        self.target_movement_seconds = max(60, int(target_movement_minutes) * 60)

    def plan(self, spec, *, work_id="work") -> WorkPlan:
        bpm = max(1, int(getattr(spec, "bpm", 90)))
        beats = int(str(getattr(spec, "meter", "4/4")).split("/")[0] or 4)
        bars = max(1, int(getattr(spec, "bars", 16) or 16))
        sec = getattr(spec, "seconds", None)
        if sec is None:
            sec = bars * beats * 60.0 / bpm
        sec = float(sec)
        # 预估小节数；若 spec 已给 bars，优先使用
        total_bars = bars if bars > 1 else max(1, round(sec * bpm / (60.0 * beats)))
        n_mov = 1 if sec < 480 else max(1, int(round(sec / self.target_movement_seconds)))
        n_mov = max(n_mov, int(getattr(spec, "movement_count", 1) or 1))
        out = []
        cursor = 0
        for mi in range(n_mov):
            left = n_mov - mi
            mb = max(1, (total_bars - cursor) // left)
            end = total_bars if mi == n_mov - 1 else min(total_bars, cursor + mb)
            sections = []
            span = max(1, end - cursor)
            for si in range(self.sections_per_movement):
                a = cursor + span * si // self.sections_per_movement
                b = cursor + span * (si + 1) // self.sections_per_movement
                if b > a:
                    sections.append(SectionSpec(si, a, b))
            out.append(MovementSpec(mi, n_mov, cursor, end, sections))
            cursor = end
        return WorkPlan(work_id, sec, total_bars, out)


class SectionGenerator:
    """接口壳：把 SectionPlan 交给已有生成器；权重到位前不冒充已训练。"""
    def __init__(self, agent):
        self.agent = agent

    def generate(self, spec, section, **kw):
        return self.agent.write(spec, **kw)


class NoteDecoder:
    def decode(self, tokens):
        import tokenizer
        return tokenizer.to_score(tokens)
