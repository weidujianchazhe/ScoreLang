# -*- coding: utf-8 -*-
"""长曲切分：按小节窗口生成段样本，并保留作品/位置/时长桶。"""
from __future__ import annotations

import copy
from dataclasses import dataclass

import tokenizer


def duration_bucket(seconds):
    s = float(seconds)
    if s < 60: return "fragment"
    if s < 180: return "short"
    if s < 300: return "standard"
    if s < 900: return "long"
    if s < 3600: return "epic"
    return "multi_hour"


def hierarchy_tokens(work, movement=None, section=None, position=None):
    return [f"<duration_bucket:{work.bucket}>",
            f"<work_seconds:{work.total_seconds:.1f}>"]



@dataclass
class SegmentExample:
    work_id: str
    segment_id: str
    start_bar: int
    end_bar: int
    position: float
    bucket: str
    seconds: float
    score: object
    tokens: list
    scope: str = "section"
    completeness: str = "fragment"
    end_reason: str = "segment"


def _bar_units(score):
    return max(1, int(score.grid_units_per_quarter) * int(getattr(score, "time_beats", 4)))


def _seconds(score, time_base_us=500_000):
    if not score.notes:
        return 0.0
    end = max(n.onset + n.duration for n in score.notes)
    return end * time_base_us / float(score.grid_units_per_quarter) / 1_000_000.0


def split_score(score, work_id: str, *, max_bars=64, overlap_bars=4,
                time_base_us=500_000, default_scope="work",
                default_completeness="complete", default_end_reason="complete"):
    """按小节切；短曲整曲，长曲带 overlap 的段。"""
    bar = _bar_units(score)
    total_bars = max(1, max((n.onset + n.duration) for n in score.notes) // bar + 1) if score.notes else 1
    total_sec = _seconds(score, time_base_us)
    bucket = duration_bucket(total_sec)
    if total_bars <= max_bars:
        return [SegmentExample(work_id, f"{work_id}:0", 0, total_bars, 0.0,
                               bucket, total_sec, score,
                               _tokens(score, work_id, total_sec, bucket, 0.0, 0,
                                       scope=default_scope,
                                       completeness=default_completeness,
                                       end_reason=default_end_reason),
                               default_scope, default_completeness, default_end_reason)]

    out = []
    start = 0
    idx = 0
    while start < total_bars:
        end = min(total_bars, start + max_bars)
        notes = [n for n in score.notes
                 if start * bar <= n.onset < end * bar]
        if notes:
            sub = copy.copy(score)
            sub.notes = notes
            sec = _seconds(sub, time_base_us)
            pos = start / max(1, total_bars)
            end_reason = "work_end" if end >= total_bars else "segment"
            out.append(SegmentExample(work_id, f"{work_id}:{idx}", start, end,
                                      pos, bucket, sec, sub,
                                      _tokens(sub, work_id, total_sec, bucket, pos, idx,
                                              scope="section", completeness="fragment",
                                              end_reason=end_reason),
                                      "section", "fragment", end_reason))
            idx += 1
        if end >= total_bars:
            break
        start = max(start + 1, end - overlap_bars)
    return out


def _tokens(score, work_id, total_sec, bucket, pos, idx, *,
            scope=None, completeness=None, end_reason=None):
    base = tokenizer.tokenize(score, include_conditions=True,
                              scope=scope, completeness=completeness,
                              end_reason=end_reason)
    extra = hierarchy_tokens(
        type("W", (), {"bucket": bucket, "total_seconds": total_sec})(),
        None, None, pos)
    return base[:1] + extra + base[1:]
