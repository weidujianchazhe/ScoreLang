# -*- coding: utf-8 -*-
"""中文人声合成（对外入口）。

**结构**（2026-11-18 重写）：

    ms 发音段 ──sing_score──▶ 逐音素时间表 ──sing_formant──▶ 波形
                 （前端：段级时间/声调/音色查表）   （后端：脉冲+共振峰）

旧版本在这一个文件里既解析又合成，结果是**段级绝对时间被丢掉了**：
`vocal_plan.SegmentPlan` 只留 `dur_us`，渲染时按 `n * dur/total` 等比摊——
段与段之间的空档（声母早收、韵尾晚起）全部消失；声调也在每个段上各走一遍，
一个三声字在三段里做三次 214。

现在：前端把 `onset_us`/`release_us` 原样搬过来，后端逐样本跟共振峰，
段级语义（含段级声调与转音）第一次真正落到了声音上。

对外只保留 `sing(plan, doc)` / `sing_with_transitions(plan, doc)` / `SR`。
`plan` 参数保留是为了兼容旧调用，实际以 `doc` 的段为准（plan 里没有时间）。
"""
from __future__ import annotations

import numpy as np

import sing_formant
import sing_score

SR = 44100


def sing(plan=None, doc=None, *, sr: int = SR, tail_s: float = 0.3,
         tone_semis: float = 1.2, vibrato_semis: float = 0.32) -> np.ndarray:
    """把一首曲子的人声渲染成整段波形（单声道 float32，峰值 0.9）。"""
    if doc is None:
        doc = plan          # 允许 sing(doc)
        plan = None
    sch = sing_score.build_schedule(doc)
    if not sch.notes:
        sch = sing_score.build_hum_schedule(doc)
    return sing_formant.render(sch, sr=sr, tail_s=tail_s,
                               tone_semis=tone_semis, vibrato_semis=vibrato_semis)


def sing_with_transitions(plan=None, doc=None, *, sr: int = SR, tail_s: float = 0.4,
                          **kw) -> np.ndarray:
    """旧接口：转折信息现在由 `sing_score` 从段上直接读，行为等同 `sing`。"""
    return sing(plan, doc, sr=sr, tail_s=tail_s, **kw)


def schedule(doc, instrument_id: int | None = None):
    """调试用：拿到前端产出的时间表（可 json 化）。"""
    return sing_score.build_schedule(doc, instrument_id)
