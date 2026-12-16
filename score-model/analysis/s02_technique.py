# -*- coding: utf-8 -*-
"""S02 技巧/织体测量：和弦、琶音、音阶、重复、跳进、单线条、手交叉。

只给客观计数与位置，不给“难度分/好听分”。
"""
from __future__ import annotations

FEATURE_VERSION = "s02-technique-1"


def _attr(n, name, default=None):
    return getattr(n, name, default)


def _bar_units(score):
    try:
        return max(1, int(score.grid_units_per_quarter) * int(score.time_beats))
    except Exception:
        return 1920


def _notes(score):
    return list(getattr(score, "notes", []) or [])


def _lines(score):
    out = {}
    for n in _notes(score):
        key = (int(_attr(n, "instrument_id", 1) or 1), str(_attr(n, "voice", "")))
        out.setdefault(key, []).append(n)
    for v in out.values():
        v.sort(key=lambda n: (int(_attr(n, "onset", 0)), int(_attr(n, "duration", 0))))
    return out


def _semi(n):
    try:
        return int(n.pitch.semitone)
    except Exception:
        return 0


def _bar(n, bar):
    return int(_attr(n, "onset", 0)) // bar + 1


def _chords(score, bar):
    groups = {}
    for n in _notes(score):
        groups.setdefault(int(_attr(n, "onset", 0)), []).append(n)
    chords, dyads = [], []
    for onset, g in sorted(groups.items()):
        semis = sorted({_semi(x) for x in g})
        if len(semis) >= 3:
            chords.append({"bar": onset // bar + 1, "onset": onset,
                           "size": len(semis), "pitches": semis})
        elif len(semis) == 2:
            dyads.append({"bar": onset // bar + 1, "onset": onset,
                          "pitches": semis})
    return chords, dyads


def _runs(notes, *, min_len=4, same_dir=True, max_step=None, gap_units=None):
    """在一条线上找连续同向/步进型走句。"""
    out = []
    if len(notes) < min_len:
        return out
    cur = [notes[0]]
    for a, b in zip(notes, notes[1:]):
        ok = int(_attr(b, "onset", 0)) > int(_attr(a, "onset", 0))
        if gap_units is not None:
            ok = ok and int(_attr(b, "onset", 0)) - int(_attr(a, "onset", 0)) <= gap_units
        d = _semi(b) - _semi(a)
        if same_dir and len(cur) >= 2:
            prev = _semi(cur[-1]) - _semi(cur[-2])
            ok = ok and (d > 0) == (prev > 0) and d != 0
        if max_step is not None:
            ok = ok and 0 < abs(d) <= max_step
        if ok:
            cur.append(b)
        else:
            if len(cur) >= min_len:
                out.append(cur)
            cur = [b]
    if len(cur) >= min_len:
        out.append(cur)
    return out


def analyze(score) -> dict:
    bar = _bar_units(score)
    notes = _notes(score)
    n = len(notes)
    bars = max(1, int((max([int(_attr(x, "onset", 0)) for x in notes] or [0])) // bar + 1))
    chords, dyads = _chords(score, bar)
    lines = _lines(score)

    arps, scales = [], []
    for key, ns in lines.items():
        for run in _runs(ns, min_len=4, same_dir=True):
            span = max(_semi(x) for x in run) - min(_semi(x) for x in run)
            if span >= 12:
                arps.append({"line": list(key), "bar": _bar(run[0], bar),
                             "notes": len(run), "span": span})
        for run in _runs(ns, min_len=5, same_dir=True, max_step=2):
            scales.append({"line": list(key), "bar": _bar(run[0], bar),
                           "notes": len(run)})

    repeated, leaps = 0, 0
    for key, ns in lines.items():
        for a, b in zip(ns, ns[1:]):
            d = _semi(b) - _semi(a)
            if d == 0 and int(_attr(b, "onset", 0)) - int(_attr(a, "onset", 0)) <= 2 * bar:
                repeated += 1
            if abs(d) >= 12:
                leaps += 1

    # 每小节活动线数 → 单线条小节（solo 候选）
    active = {}
    for key, ns in lines.items():
        for x in ns:
            active.setdefault(_bar(x, bar), set()).add(key)
    mono = [b for b, ks in active.items() if len(ks) == 1]
    solo_ratio = len(mono) / max(1, len(active))

    # 手交叉：同刻 RH 低于 LH
    by_onset = {}
    for x in notes:
        by_onset.setdefault(int(_attr(x, "onset", 0)), []).append(x)
    crossings = 0
    for onset, g in by_onset.items():
        rh = [x for x in g if str(_attr(x, "voice", "")).upper().startswith("RH")]
        lh = [x for x in g if str(_attr(x, "voice", "")).upper().startswith("LH")]
        if rh and lh and min(_semi(x) for x in rh) < max(_semi(x) for x in lh):
            crossings += 1

    acts = {}
    for a in list(getattr(score, "actions", []) or []):
        k = str(_attr(a, "kind", "?"))
        acts[k] = acts.get(k, 0) + 1
    arts = {}
    for a in list(getattr(score, "articulations", []) or []):
        k = str(_attr(a, "kind", _attr(a, "name", "?")))
        arts[k] = arts.get(k, 0) + 1
    tech = sum(acts.values()) + sum(arts.values())

    return {
        "notes": n,
        "bars": bars,
        "chords": len(chords),
        "chord_max": max([c["size"] for c in chords] or [0]),
        "dyads": len(dyads),
        "chord_rate": round(len(chords) / max(1, bars), 3),
        "arpeggios": len(arps),
        "arpeggio_rate": round(len(arps) / max(1, bars), 3),
        "scale_runs": len(scales),
        "scale_rate": round(len(scales) / max(1, bars), 3),
        "repeated_notes": repeated,
        "large_leaps": leaps,
        "solo_bars": len(mono),
        "solo_ratio": round(solo_ratio, 3),
        "hand_crossings": crossings,
        "actions": sum(acts.values()),
        "articulations": sum(arts.values()),
        "technique_density": round(tech / max(1, n), 4),
        "per_note": round(tech / max(1, n), 4),
        "per_bar": round(tech / max(1, bars), 4),
        "events": {"chords": chords[:20], "arpeggios": arps[:20],
                   "scales": scales[:20]},
        "feature_version": FEATURE_VERSION,
    }


def feature_names() -> list:
    return ["chords", "chord_rate", "arpeggios", "arpeggio_rate",
            "scale_runs", "scale_rate", "repeated_notes", "large_leaps",
            "solo_bars", "solo_ratio", "hand_crossings",
            "actions", "articulations", "technique_density"]
