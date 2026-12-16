# -*- coding: utf-8 -*-
"""MS / S02 事件流词表与 tokenizer。

只做“无损编码 + 稳定 ID”，不掺语义标签。
当前覆盖 Note / Rest / Action / Pedal 的核心字段；扩展字段必须升 `VOCAB_VERSION`。
"""
from __future__ import annotations

import json
from pathlib import Path

VOCAB_VERSION = "ms-token-3"
SUPPORTED_VOCAB_VERSIONS = ("ms-token-1", "ms-token-2", "ms-token-3")
SPECIALS = ["<pad>", "<bos>", "<eos>", "<unk>"]


def _attr(obj, name, default=None):
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _spell(note) -> str:
    p = _attr(note, "pitch", None)
    if p is None:
        return "?"
    try:
        return p.spelling
    except Exception:
        return f"{_attr(p, 'step', '?')}{_attr(p, 'alter', 0)}{_attr(p, 'octave', 0)}"


def _rel(v) -> str:
    return str(v) if v is not None else "NA"


def _dyn(v) -> str:
    return "NA" if v is None else str(int(v))


def _iid(v) -> int:
    s = str(v)
    if s.startswith("P") and s[1:].isdigit():
        return int(s[1:])
    return int(v)


def _end_seconds(score, time_base_us=500_000):
    notes = list(_attr(score, "notes", []) or [])
    if not notes:
        return 0.0
    end = max(int(_attr(n, "onset", 0)) + int(_attr(n, "duration", 0)) for n in notes)
    guq = int(_attr(score, "grid_units_per_quarter", 480) or 480)
    return end * time_base_us / guq / 1_000_000.0


def _bucket(seconds):
    s = float(seconds)
    if s < 60:
        return "fragment"
    if s < 180:
        return "short"
    if s < 300:
        return "standard"
    if s < 900:
        return "long"
    if s < 3600:
        return "epic"
    return "multi_hour"


def tokenize(score, *, include_ids: bool = False, include_conditions: bool = False,
             scope: str | None = None, completeness: str | None = None,
             end_reason: str | None = None) -> list[str]:
    """ScoreV02 → token 序列；ID 默认不进入训练词表。"""
    toks = ["<bos>"]
    if include_conditions:
        bars = max([int(getattr(n, "measure", 0)) for n in list(_attr(score, "notes", []) or [])] + [0]) + 1
        sec = _end_seconds(score)
        toks += ["<task:compose>", f"<bars:{bars}>",
                 f"<work_seconds:{sec:.1f}>", f"<duration_bucket:{_bucket(sec)}>"]
        if scope:
            toks.append(f"<scope:{scope}>")
        if completeness:
            toks.append(f"<completeness:{completeness}>")
        if end_reason:
            toks.append(f"<end_reason:{end_reason}>")
        counts = {}
        parts = getattr(score, "parts", None)
        for ins in list(_attr(score, "instruments", []) or []):
            typ = str(_attr(ins, "type", "piano"))
            counts[typ] = counts.get(typ, 0) + 1
            iid = _iid(_attr(ins, "id", _attr(ins, "instrument_id", 1)))
            toks.append(f"<part:p{iid}>")
            count = _attr(ins, "count", _attr(ins, "player_count", None))
            if count:
                toks.append(f"<player_count:{iid}:{int(count)}>")
            role = _attr(ins, "role", None)
            if role:
                toks.append(f"<role:{role}>")
        if parts:
            for p in parts:
                if not isinstance(p, dict):
                    continue
                pid = str(p.get("part_id") or p.get("instrument_id") or "?")
                if str(p.get("part_id", "")).startswith("p"):
                    pid = str(p["part_id"])[1:]
                if p.get("player_count") is not None:
                    toks.append(f"<player_count:{pid}:{int(p['player_count'])}>")
                if p.get("role"):
                    toks.append(f"<role:{p['role']}>")
        for typ, n in sorted(counts.items()):
            toks.append(f"<inst_count:{typ}:{n}>")
    toks.append(f"<grid:{_attr(score, 'grid_units_per_quarter', 480)}>")
    toks.append(f"<key:{_attr(score, 'key_fifths', 0)}>")
    toks.append(f"<meter:{_attr(score, 'time_beats', 4)}/{_attr(score, 'time_beat_type', 4)}>")
    for ins in list(_attr(score, "instruments", []) or []):
        iid = _iid(_attr(ins, "id", _attr(ins, "instrument_id", 1)))
        typ = _attr(ins, "type", "?")
        sub = _attr(ins, "subtype", None)
        toks.append(f"<inst:{iid}:{typ}:{sub or '-'}>")

    events = sorted(
        list(_attr(score, "notes", []) or []) + list(_attr(score, "rests", []) or []),
        key=lambda e: (int(_attr(e, "measure", 0)), int(_attr(e, "onset", 0)),
                       str(_attr(e, "voice", "")), str(_attr(e, "id", ""))))
    last_bar = None
    for e in events:
        bar = int(_attr(e, "measure", 0))
        if bar != last_bar:
            toks.append(f"<bar:{bar}>")
            last_bar = bar
        kind = "note" if hasattr(e, "pitch") else "rest"
        toks.append(f"<{kind}>")
        if include_ids:
            toks.append(f"<id:{_attr(e, 'id', '?')}>")
        toks.append(f"<t:{int(_attr(e, 'onset', 0))}>")
        toks.append(f"<dur:{int(_attr(e, 'duration', 0))}>")
        toks.append(f"<voice:{_attr(e, 'voice', '')}>")
        toks.append(f"<staff:{_attr(e, 'staff', '')}>")
        toks.append(f"<inst:{int(_attr(e, 'instrument_id', 1))}>")
        if kind == "note":
            toks.append(f"<p:{_spell(e)}>")
            toks.append(f"<dyn:{_dyn(_attr(e, 'dynamics_permille', None))}>")
            toks.append(f"<rel:{_rel(getattr(e, 'release_state', None))}>")
            for tech in sorted(set(getattr(e, "techniques", None) or [])):
                toks.append(f"<tech:{tech}>")

    for a in list(_attr(score, "actions", []) or []):
        toks.append(f"<act:{_attr(a, 'kind', '?')}:{_attr(a, 'target_id', '?')}:{int(_attr(a, 'strength', 1000))}>")
    for p in list(_attr(score, "pedal_marks", []) or []):
        toks.append(f"<pedal:{_attr(p, 'pedal_type', '?')}:{_attr(p, 'action_notated', '?')}:"
                    f"{int(_attr(p, 'onset', 0))}:{_dyn(_attr(p, 'depth_permille', None))}>")
    toks.append("<eos>")
    return toks


def decode_events(tokens: list[str]) -> list[dict]:
    """把 token 序列还原成 note/rest 事件字典（用于 lossless 校验）。"""
    out = []
    cur = None
    for tok in tokens:
        if tok in ("<note>", "<rest>"):
            if cur:
                out.append(cur)
            cur = {"kind": tok[1:-1]}
        elif cur is not None and tok.startswith("<") and tok.endswith(">"):
            body = tok[1:-1]
            if ":" not in body:
                continue
            k, v = body.split(":", 1)
            if k == "p":
                cur["pitch"] = v
            elif k == "t":
                cur["onset"] = int(v)
            elif k == "dur":
                cur["duration"] = int(v)
            elif k == "dyn":
                cur["dynamics"] = None if v == "NA" else int(v)
            elif k == "rel":
                cur["release"] = None if v == "NA" else v
            elif k in ("id", "voice", "staff", "inst"):
                cur[k] = v
    if cur:
        out.append(cur)
    return out


def _parse_spell(text: str):
    import re
    m = re.match(r"^([A-G])(bb|b|#|##)?(-?\d+)$", text)
    if not m:
        raise ValueError(f"无法解析音高：{text}")
    alter = {"bb": -2, "b": -1, None: 0, "#": 1, "##": 2}[m.group(2)]
    return m.group(1), alter, int(m.group(3))


def to_score(tokens: list[str]):
    """token → ScoreV02（核心 note/rest 字段；用于生成后渲染）。"""
    import model_v02 as mv
    grid, key, beats, beat_type = 480, 0, 4, 4
    instruments = []
    notes, rests = [], []
    events = []
    cur = None
    bar = 0
    for tok in tokens:
        if tok == "<eos>":
            break
        if not (tok.startswith("<") and tok.endswith(">")):
            continue
        body = tok[1:-1]
        if body.startswith("grid:"):
            grid = int(body.split(":", 1)[1])
        elif body.startswith("key:"):
            key = int(body.split(":", 1)[1])
        elif body.startswith("meter:"):
            b = body.split(":", 1)[1].split("/")
            beats, beat_type = int(b[0]), int(b[1])
        elif body.startswith("inst:") and body.count(":") >= 3:
            _, iid, typ, sub = body.split(":", 3)
            typ = "acoustic_grand_piano" if typ == "piano" else typ
            instruments.append({"id": _iid(iid), "type": typ,
                                "subtype": None if sub == "-" else sub,
                                "section": "keyboard"})
        elif body.startswith("bar:"):
            bar = int(body.split(":", 1)[1])
        elif body in ("note", "rest"):
            if cur is not None:
                events.append(cur)
            cur = {"kind": body, "measure": bar, "pitch": None,
                   "onset": 0, "duration": 0, "voice": "", "staff": "",
                   "id": "", "inst": 1, "dyn": None, "rel": "given"}
        elif cur is not None:
            k, v = body.split(":", 1) if ":" in body else (body, "")
            if k == "id":
                cur["id"] = v
            elif k == "t":
                cur["onset"] = int(v)
            elif k == "dur":
                cur["duration"] = int(v)
            elif k == "voice":
                cur["voice"] = v
            elif k == "staff":
                cur["staff"] = v
            elif k == "inst":
                cur["inst"] = int(v)
            elif k == "p":
                cur["pitch"] = v
            elif k == "dyn":
                cur["dyn"] = None if v == "NA" else int(v)
            elif k == "rel":
                cur["rel"] = None if v == "NA" else v
    if cur is not None:
        events.append(cur)
    for i, d in enumerate(events):
        eid = d["id"] or f"L{i + 1:08d}"
        if d["kind"] == "note":
            step, alter, octv = _parse_spell(d.get("pitch") or "C4")
            notes.append(mv.NoteEvent(
                id=eid, onset=d["onset"], duration=d["duration"], voice=d["voice"],
                staff=d["staff"], measure=d["measure"],
                pitch=mv.PitchSpell(step, alter, octv),
                dynamics_permille=d.get("dyn"),
                release_state=d.get("rel") or "given", instrument_id=d["inst"]))
        else:
            rests.append(mv.RestEvent(id=eid, onset=d["onset"], duration=d["duration"],
                                      voice=d["voice"], staff=d["staff"],
                                      measure=d["measure"]))
    if not instruments:
        instruments = [{"id": 1, "type": "acoustic_grand_piano",
                        "subtype": None, "section": "keyboard"}]
    declared = {int(i["id"]) for i in instruments}
    for n in notes:
        iid = int(getattr(n, "instrument_id", 1))
        if iid not in declared:
            instruments.append({"id": iid, "type": "acoustic_grand_piano",
                                "subtype": None, "section": "keyboard"})
            declared.add(iid)
    return mv.ScoreV02(title="generated", grid_units_per_quarter=grid,
                       key_fifths=key, time_beats=beats, time_beat_type=beat_type,
                       notes=notes, rests=rests, instruments=instruments)


class Vocab:
    def __init__(self, tokens=None):
        toks = list(SPECIALS)
        if tokens:
            toks += [t for t in tokens if t not in toks]
        self.itos = toks
        self.stoi = {t: i for i, t in enumerate(self.itos)}

    @classmethod
    def build(cls, sequences, extra=None):
        seen = set()
        for seq in sequences:
            seen.update(seq)
        if extra:
            seen.update(extra)
        return cls(sorted(seen))

    def __len__(self):
        return len(self.itos)

    @property
    def pad_id(self):
        return self.stoi["<pad>"]

    @property
    def unk_id(self):
        return self.stoi["<unk>"]

    def encode(self, tokens, add_special=False):
        ids = [self.stoi.get(t, self.unk_id) for t in tokens]
        if add_special:
            ids = [self.stoi["<bos>"]] + ids + [self.stoi["<eos>"]]
        return ids

    def decode(self, ids):
        return [self.itos[i] if 0 <= i < len(self.itos) else "<unk>" for i in ids]

    def extend(self, tokens):
        """只追加，不重排；返回新增 token。"""
        added = []
        for t in tokens:
            if t not in self.stoi:
                self.stoi[t] = len(self.itos)
                self.itos.append(t)
                added.append(t)
        return added

    def save(self, path):
        Path(path).write_text(json.dumps(
            {"version": VOCAB_VERSION, "tokens": self.itos},
            ensure_ascii=False, indent=1), encoding="utf-8")

    @classmethod
    def load(cls, path):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if data.get("version") not in SUPPORTED_VOCAB_VERSIONS:
            raise ValueError(f"vocab 版本不匹配：{data.get('version')}")
        return cls(data["tokens"])
