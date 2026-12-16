# -*- coding: utf-8 -*-
"""长曲分层：Work → Movement → Section → Segment。"""
from __future__ import annotations

from dataclasses import dataclass, field

BUCKETS = (
    ("short", 60.0, 180.0),
    ("standard", 180.0, 300.0),
    ("long", 300.0, 900.0),
    ("epic", 900.0, 3600.0),
    ("multi_hour", 3600.0, float("inf")),
)


def duration_bucket(seconds: float) -> str:
    s = float(seconds)
    if s < 60:
        return "fragment"
    for name, lo, hi in BUCKETS:
        if lo <= s < hi:
            return name
    return "multi_hour"


@dataclass
class MovementPlan:
    index: int
    count: int
    start_bar: int
    end_bar: int
    title: str = ""


@dataclass
class SectionPlan:
    movement_index: int
    index: int
    start_bar: int
    end_bar: int
    kind: str = "section"


@dataclass
class WorkPlan:
    work_id: str
    total_seconds: float
    movements: list[MovementPlan] = field(default_factory=list)
    sections: list[SectionPlan] = field(default_factory=list)

    @property
    def bucket(self):
        return duration_bucket(self.total_seconds)


def hierarchy_tokens(work: WorkPlan, movement: MovementPlan | None = None,
                     section: SectionPlan | None = None, position: float | None = None):
    toks = [f"<duration_bucket:{work.bucket}>",
            f"<work_seconds:{work.total_seconds:.1f}>"]
    if movement:
        toks.append(f"<movement:{movement.index}/{movement.count}>")
    if section:
        toks.append(f"<section:{section.index}>")
    if position is not None:
        toks.append(f"<work_pos:{float(position):.3f}>")
    return toks
