# -*- coding: utf-8 -*-
"""生成规格：用结构化标签代替自由文本提示词。"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class MusicSpec:
    prompt: str = ""
    bars: int = 16
    seconds: float | None = None
    styles: dict[str, float] = field(default_factory=dict)
    instruments: list[str] = field(default_factory=lambda: ["piano"])
    instrument_counts: dict[str, int] = field(default_factory=dict)
    texture: str = ""
    difficulty: str = ""
    constraints: dict[str, object] = field(default_factory=dict)
    playability: str = ""
    duration_bucket: str = ""
    movement_index: int = 0
    movement_count: int = 1
    work_position: float | None = None
    scope: str = ""
    completeness: str = ""
    end_reason: str = ""
    key_fifths: int = 0
    meter: str = "4/4"
    bpm: int = 90
    seed: int | None = None
    extra: dict = field(default_factory=dict)

    def condition_tokens(self) -> list[str]:
        toks = ["<bos>", "<task:compose>", f"<bars:{int(self.bars)}>"]
        if self.seconds:
            toks.append(f"<sec:{float(self.seconds):.1f}>")
        for k, v in sorted(self.styles.items()):
            toks.append(f"<style:{k}:{float(v):.2f}>")
        for ins in self.instruments:
            toks.append(f"<inst_type:{ins}>")
        for ins, n in sorted(self.instrument_counts.items()):
            toks.append(f"<inst_count:{ins}:{int(n)}>")
        if self.texture:
            toks.append(f"<texture:{self.texture}>")
        if self.difficulty:
            toks.append(f"<difficulty:{self.difficulty}>")
        if self.playability:
            toks.append(f"<playability:{self.playability}>")
        if self.duration_bucket:
            toks.append(f"<duration_bucket:{self.duration_bucket}>")
        if self.movement_count > 1:
            toks.append(f"<movement:{self.movement_index + 1}/{self.movement_count}>")
        if self.work_position is not None:
            toks.append(f"<work_pos:{float(self.work_position):.3f}>")
        if self.scope:
            toks.append(f"<scope:{self.scope}>")
        if self.completeness:
            toks.append(f"<completeness:{self.completeness}>")
        if self.end_reason:
            toks.append(f"<end_reason:{self.end_reason}>")
        for k, v in sorted(self.constraints.items()):
            toks.append(f"<constraint:{k}:{v}>")
        toks += [f"<key:{self.key_fifths}>", f"<meter:{self.meter}>",
                 f"<bpm:{int(self.bpm)}>"]
        if self.prompt:
            toks.append(f"<text:{self.prompt}>")
        return toks


CONDITION_TOKENS = [
    "<task:compose>", "<bars:8>", "<bars:16>", "<bars:32>",
    "<texture:solo>", "<texture:chamber>", "<texture:orchestral>",
    "<difficulty:easy>", "<difficulty:medium>", "<difficulty:hard>",
    "<style:classical:1.00>", "<style:pop:1.00>", "<style:rock:1.00>",
    "<style:jazz:1.00>", "<style:modern:1.00>",
    "<inst_type:piano>", "<inst_type:strings>", "<inst_type:synth>",
    "<inst_count:piano:3>", "<inst_count:violin:5>",
    "<playability:human_plus>", "<constraint:max_span:16>",
    "<constraint:max_polyphony:4>",
    "<duration_bucket:short>", "<duration_bucket:standard>",
    "<duration_bucket:long>", "<duration_bucket:epic>",
    "<movement:1/4>", "<work_pos:0.500>",
    "<scope:work>", "<scope:section>", "<completeness:complete>",
    "<completeness:fragment>", "<end_reason:complete>", "<end_reason:segment>",
]
