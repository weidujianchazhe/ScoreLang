# -*- coding: utf-8 -*-
"""乐器 profile 与技法白名单：生成/校验共用的最小事实。"""
from __future__ import annotations

from dataclasses import dataclass, field

FAMILY_TECHNIQUES = {
    "keyboard": {"legato", "staccato", "accent", "tenuto", "pedal", "una_corda",
                 "tremolo", "arpeggio", "octave", "glissando", "leap"},
    "strings": {"arco", "pizzicato", "legato", "detache", "spiccato", "vibrato",
                "harmonic", "mute", "tremolo", "double_stop", "sul_ponticello",
                "sul_tasto", "col_legno", "glissando"},
    "brass": {"legato", "staccato", "accent", "mute", "slide", "flutter",
              "lip_trill", "double_tongue"},
    "woodwind": {"legato", "staccato", "accent", "tongue", "flutter", "mute",
                 "multiphonic", "altissimo", "double_tongue"},
    "voice": {"legato", "staccato", "vibrato", "breath", "falsetto"},
    "percussion": {"strike", "roll", "mute", "rim", "rimshot", "flam",
                   "ghost_note", "open", "closed", "cross_stick"},
    "synth": {"legato", "staccato", "pitch_bend", "modulation"},
}

TYPE_FAMILY = {
    "piano": "keyboard", "organ": "keyboard", "harpsichord": "keyboard",
    "acoustic_grand_piano": "keyboard", "bright_acoustic_piano": "keyboard",
    "violin": "strings", "viola": "strings", "cello": "strings", "double_bass": "strings",
    "guitar": "strings", "harp": "strings",
    "acoustic_guitar_nylon": "strings", "electric_guitar_clean": "strings",
    "trumpet": "brass", "trombone": "brass", "tuba": "brass", "horn": "brass",
    "flute": "woodwind", "oboe": "woodwind", "clarinet": "woodwind",
    "bassoon": "woodwind", "saxophone": "woodwind",
    "voice": "voice", "vocal_fold": "voice",
    "kit_standard": "percussion", "kit_jazz": "percussion", "taiko_drum": "percussion",
    "timpani": "percussion",
    "synth": "synth",
}


@dataclass(frozen=True)
class InstrumentProfile:
    type: str
    family: str
    techniques: set = field(default_factory=set)


def profile(instrument_type: str) -> InstrumentProfile:
    fam = TYPE_FAMILY.get(instrument_type, "keyboard")
    return InstrumentProfile(instrument_type, fam, set(FAMILY_TECHNIQUES[fam]))


def allowed_techniques(instrument_type: str) -> set:
    return profile(instrument_type).techniques


def valid_technique(instrument_type: str, technique: str) -> bool:
    return technique in allowed_techniques(instrument_type)
