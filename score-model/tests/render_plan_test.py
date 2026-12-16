# -*- coding: utf-8 -*-
"""渲染计划与匹配测试。

覆盖：
  · 计划提取：分轨、音符、复音（含 10ms 容差）、踏板、曲线、需求汇总
  · 人声：逐段音节、拖腔 binding、旧数据绑定/索引归一、无词哼唱
  · 自检：重复事件、段结构、摘要稳定、JSON 往返
  · 匹配：能力 token、策略 strict/balanced、降级留痕、阻塞原因、依赖缺失、复音不足
  · 母带目标与报告结构
"""
from __future__ import annotations

import json
import sys as _sys
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parent.parent
for _p in (ROOT, ROOT / "score", ROOT / "score" / "ms",
           ROOT / "score" / "ms" / "_core", ROOT / "score" / "perform",
           ROOT / "score" / "render", ROOT / "score" / "audio",
           ROOT / "score" / "importers", ROOT / "score" / "tools",
           ROOT / "analysis", ROOT / "score" / "scripts"):
    if str(_p) not in _sys.path:
        _sys.path.insert(0, str(_p))

import ms_author as au
import ms_events as ev
import ms_render_match as mt
import ms_render_plan as rp

R = []


def check(name, cond, detail=""):
    R.append((name, bool(cond), detail))


def raises(fn, *a, **kw):
    try:
        fn(*a, **kw)
    except Exception:
        return True
    return False


def fake_registry():
    return [
        {"id": "fake-piano", "name": "假钢琴", "roles": ["instrument"],
         "features": ["instrument.acoustic_grand_piano", "gm.program.0",
                      "pedal.sustain", "curve.dynamics"],
         "max_polyphony": 12, "quality": 5, "cost": 2, "ready": True,
         "missing": [], "requires": [], "adapter": {"stage": "midi", "argv": []}},
        {"id": "fake-gm", "name": "假 GM", "roles": ["instrument"],
         "features": ["instrument.*", "gm.program.*", "percussion.kit",
                      "pedal.sustain", "curve.dynamics"],
         "max_polyphony": 16, "quality": 3, "cost": 1, "ready": True,
         "missing": [], "requires": [], "adapter": {"stage": "midi", "argv": []}},
        {"id": "fake-vocal-char", "name": "假逐字人声", "roles": ["vocal"],
         "features": ["vocal.zh", "vocal.initial", "vocal.medial",
                      "vocal.nucleus", "vocal.coda", "vocal.melisma"],
         "max_polyphony": 1, "quality": 4, "cost": 3, "ready": True,
         "missing": [], "requires": [], "adapter": {"stage": "score", "argv": []}},
        {"id": "fake-vocal-full", "name": "假逐段人声", "roles": ["vocal"],
         "features": ["vocal.zh", "vocal.initial", "vocal.nucleus", "vocal.coda",
                      "vocal.segment_timing", "vocal.tone", "vocal.melisma"],
         "max_polyphony": 1, "quality": 4, "cost": 4, "ready": True,
         "missing": [], "requires": [], "adapter": {"stage": "score", "argv": []}},
    ]


def piano_doc():
    """三音和弦 + 单音 + 踏板 + 力度曲线。"""
    evs = au.write_chord(onset_us=0, duration_us=500_000, semitones=[60, 64, 67],
                         level="mf")
    ids = {e.id for e in evs}
    evs += au.write_note(onset_us=500_000, duration_us=500_000, semitone=72,
                         level="p", used_ids=ids)
    doc = au.to_document(evs, instruments=[au.make_instrument("P1",
                                                             "acoustic_grand_piano")],
                         pedals=[au.write_pedal(1, "sustain", 0, 900_000)])
    doc.curves.append(ev.CurvePoint(instrument_id=1, param="dynamics", time_us=0,
                                    value=800))
    return doc


def vocal_doc(full=True, tone=2, second_text=None):
    """一个字 + 拖腔；full=True 时按 zh/ch/ang 拆段。"""
    units = au.vocal_units("chang", tone) if full else [("nucleus", "长", tone)]
    used_ids, used_binds = set(), set()
    e1, s1 = au.write_vocal(units=units, onset_us=0, duration_us=600_000,
                            semitone=62, level="mp", used_ids=used_ids,
                            used_bindings=used_binds)
    bind = s1[0].binding_id
    used_ids |= {e.id for e in e1}
    if second_text is None:
        second = [u for u in units if u[0] != "initial"]
    else:
        second = [("nucleus", second_text, tone)]
    e2, s2 = au.write_vocal(units=second, onset_us=600_000, duration_us=600_000,
                            semitone=64, binding=bind, used_ids=used_ids,
                            used_bindings=used_binds)
    return au.to_document(e1 + e2,
                          instruments=[au.make_instrument("P1", "soprano")],
                          segments=s1 + s2)


def legacy_binding_doc():
    """两行不同字共用一个 binding —— 旧数据偏差。"""
    used = set()
    e1, s1 = au.write_vocal(units=[("nucleus", "啊", 4)], onset_us=0,
                            duration_us=500_000, semitone=62, binding="B00001",
                            used_ids=used)
    used |= {e.id for e in e1}
    e2, s2 = au.write_vocal(units=[("nucleus", "翻", 4)], onset_us=500_000,
                            duration_us=500_000, semitone=64, binding="B00001",
                            used_ids=used)
    return au.to_document(e1 + e2,
                          instruments=[au.make_instrument("P1", "soprano")],
                          segments=s1 + s2)


# ══════════════════════════════════════════════════════════════════
# 1. 计划提取
# ══════════════════════════════════════════════════════════════════
pp = rp.build(piano_doc(), "piano.md")
check("P01 单轨", len(pp["tracks"]) == 1, str(len(pp["tracks"])))
check("P02 事件数 4", pp["stats"]["events"] == 4, str(pp["stats"]["events"]))
track = pp["tracks"][0]
check("P03 复音 3（和弦）", track["stats"]["max_polyphony"] == 3,
      str(track["stats"]["max_polyphony"]))
check("P04 踏板被收进轨道", len(track["pedals"]) == 1 and
      track["pedals"][0]["kind"] == "sustain", str(track["pedals"]))
check("P05 曲线按乐器归属", len(track["curves"]) == 1 and
      track["curves"][0]["param"] == "dynamics", str(track["curves"]))
tokens = {r["token"] for r in track["requirements"]}
check("P06 需求含乐器/GM/踏板/曲线",
      {"instrument.acoustic_grand_piano", "gm.program.0",
       "pedal.sustain", "curve.dynamics"} <= tokens, str(sorted(tokens)))
check("P07 力度状态与 MIDI 力度",
      track["events"][0]["dynamics_state"] == "VALUE" and
      track["events"][0]["velocity"] == 80,
      f"{track['events'][0]['dynamics_state']} / {track['events'][0]['velocity']}")
check("P08 计划自检通过", pp["issues"] == [], str(pp["issues"]))
check("P09 摘要稳定", rp.build(piano_doc(), "piano.md")["digest"] == pp["digest"])
check("P10 JSON 往返", rp.loads(rp.dumps(pp))["digest"] == pp["digest"])

# 复音容差：1µs 级首尾相接不算二声部
tight = [{"onset_us": 0, "end_us": 500_000, "_end_us": 500_000},
         {"onset_us": 499_999, "end_us": 900_000, "_end_us": 900_000}]
check("P11 10ms 内重叠不算复音", rp.max_polyphony(tight) == 1,
      str(rp.max_polyphony(tight)))

# ══════════════════════════════════════════════════════════════════
# 2. 人声计划
# ══════════════════════════════════════════════════════════════════
vp = rp.build(vocal_doc(), "vocal.md")
vt = vp["tracks"][0]
check("V01 识别为声乐轨", vt["role"] == "vocal" and vt["vocal"]["mode"] == "lyrics",
      vt["role"])
check("V02 两个音节", len(vt["vocal"]["syllables"]) == 2,
      str(len(vt["vocal"]["syllables"])))
first = vt["vocal"]["syllables"][0]
check("V03 首字三段 ch/a/ng",
      [s["kind"] for s in first["segments"]] == ["initial", "nucleus", "coda"],
      str([s["kind"] for s in first["segments"]]))
check("V04 段文本与时间", first["text"] == "chang" and
      all(s["dur_us"] > 0 for s in first["segments"]),
      f"{first['text']} {[s['dur_us'] for s in first['segments']]}")
check("V05 多段 → 段级时序是结构性要求",
      any(r["token"] == "vocal.segment_timing" and r["severity"] == "structural"
          for r in vt["requirements"]),
      str([(r["token"], r["severity"]) for r in vt["requirements"]]))
check("V06 拖腔被标记", vt["vocal"]["syllables"][1]["melisma"] is True)
check("V07 拖腔共享 binding",
      vt["vocal"]["syllables"][0]["binding_id"] == vt["vocal"]["syllables"][1]["binding_id"])
check("V08 拖腔次音没有声母", not vt["vocal"]["syllables"][1]["has_initial"])

# 单段（整字）人声不应要求段级时序
sp = rp.build(vocal_doc(full=False, tone=4), "single.md")
st = sp["tracks"][0]
check("V09 整字人声不要求段级时序",
      not any(r["token"] == "vocal.segment_timing" for r in st["requirements"]),
      str([r["token"] for r in st["requirements"]]))
check("V10 整字人声记录声调（cosmetic）",
      any(r["token"] == "vocal.tone" and r["severity"] == "cosmetic"
          for r in st["requirements"]),
      str([(r["token"], r["severity"]) for r in st["requirements"]]))

lp = rp.build(legacy_binding_doc(), "legacy.md")
lt = lp["tracks"][0]
codes = [i["code"] for i in lp["issues"]]
check("L01 同 binding 不同字被拆开",
      lt["vocal"]["syllables"][0]["binding_id"] !=
      lt["vocal"]["syllables"][1]["binding_id"],
      str([s["binding_id"] for s in lt["vocal"]["syllables"]]))
check("L02 绑定偏差有告警", "binding-not-per-syllable" in codes, str(codes))
check("L03 拆分后不误报拖腔",
      not any(r["token"] == "vocal.melisma" for r in lt["requirements"]),
      str([r["token"] for r in lt["requirements"]]))

hum_doc = au.to_document(
    au.write_note(onset_us=0, duration_us=500_000, semitone=64, level="mp"),
    instruments=[au.make_instrument("P1", "soprano")])
hp = rp.build(hum_doc, "hum.md")
ht = hp["tracks"][0]
check("H01 无词声乐轨 → 哼唱", ht["vocal"]["mode"] == "hum", ht["vocal"]["mode"])
check("H02 哼唱需求", any(r["token"] == "vocal.hum" for r in ht["requirements"]),
      str([r["token"] for r in ht["requirements"]]))
check("H03 哼唱不算错误",
      not any(i["level"] == "error" for i in hp["issues"]), str(hp["issues"]))

# 自检能抓重复事件
bad = json.loads(json.dumps(pp))
bad["tracks"].append(json.loads(json.dumps(track)))
bad_codes = [i["code"] for i in rp.validate(bad)]
check("J01 自检抓重复事件", "duplicate-event" in bad_codes, str(bad_codes))

# ══════════════════════════════════════════════════════════════════
# 3. 匹配
# ══════════════════════════════════════════════════════════════════
REG = fake_registry()
job_p = mt.match_plan(pp, REG, "balanced")
check("M01 钢琴 → 假钢琴", job_p["tracks"][0]["renderer"] == "fake-piano",
      str(job_p["tracks"][0]["renderer"]))
check("M02 钢琴结论 ready", job_p["status"] == "ready", job_p["status"])

orch = rp.build(
    au.to_document(au.write_note(onset_us=0, duration_us=500_000, semitone=67,
                                 level="mf"),
                   instruments=[au.make_instrument("P1", "violin")]), "orch.md")
job_o = mt.match_plan(orch, REG, "balanced")
check("M03 小提琴 → GM 而非钢琴",
      job_o["tracks"][0]["renderer"] == "fake-gm",
      str(job_o["tracks"][0]["renderer"]))
piano_cand = next(c for c in mt.match_track(orch["tracks"][0], REG)["candidates"]
                  if c["renderer"] == "fake-piano")
check("M04 音色不匹配的候选给出结构性原因",
      piano_cand["status"] == "blocked" and
      any("instrument.violin" in r for r in piano_cand["reasons"]),
      str(piano_cand["reasons"]))

# 去掉"逐段人声"这个理想引擎：现实里就只剩逐字人声
REG_NO_FULL = [r for r in REG if r["id"] != "fake-vocal-full"]
job_v = mt.match_plan(vp, REG_NO_FULL, "balanced")
check("M05 多段人声在 balanced 下被阻塞", job_v["status"] == "blocked", job_v["status"])
check("M06 阻塞原因是段级时序",
      any(r["token"] == "vocal.segment_timing" for b in job_v["blocked"]
          for r in b["requirements"]) and
      "segment_timing" in " ".join(b["hint"] for b in job_v["blocked"]),
      str([q["token"] for b in job_v["blocked"] for q in b["requirements"]]))
check("M07 逐段人声渲染器可以选中",
      mt.match_track(vt, REG)["chosen"]["renderer"] == "fake-vocal-full",
      str(mt.match_track(vt, REG)["chosen"]["renderer"] if
          mt.match_track(vt, REG)["chosen"] else None))

job_s = mt.match_plan(sp, REG_NO_FULL, "balanced")
check("M08 整字人声 → 逐字人声（有降级）",
      job_s["tracks"][0]["renderer"] == "fake-vocal-char" and
      job_s["tracks"][0]["status"] == "degraded",
      f"{job_s['tracks'][0]['renderer']} / {job_s['tracks'][0]['status']}")
check("M09 声调缺失记为降级",
      any(d["token"] == "vocal.tone" for d in job_s["tracks"][0]["degradations"]),
      str(job_s["tracks"][0]["degradations"]))
job_s_strict = mt.match_plan(sp, REG_NO_FULL, "strict")
check("M10 strict 把降级变成阻塞", job_s_strict["status"] == "blocked",
      job_s_strict["status"])

poly_doc = au.to_document(
    au.write_chord(onset_us=0, duration_us=500_000, semitones=[60, 62, 64, 65],
                   level="mf"),
    instruments=[au.make_instrument("P1", "acoustic_grand_piano")])
poly_plan = rp.build(poly_doc, "poly.md")
narrow = [dict(REG[0], **{"max_polyphony": 2})]
check("M11 复音不足被阻塞",
      mt.match_track(poly_plan["tracks"][0], narrow)["blocked"] is True)

missing = [dict(REG[0], ready=False,
                missing=[{"what": "假音色库", "path": "/nope", "kind": "file"}])]
res_missing = mt.match_track(pp["tracks"][0], missing)
check("M12 依赖缺失被阻塞",
      res_missing["blocked"] and any("依赖缺失" in r for r in res_missing["candidates"][0]["reasons"]),
      str(res_missing["candidates"][0]["reasons"]))

# 能力 token 通配
check("M13 前缀通配生效",
      mt.supports(REG[1], "instrument.violin") and
      mt.supports(REG[1], "gm.program.40") and
      not mt.supports(REG[0], "instrument.violin"))

# 策略权重不同 → 分数不同
pa = mt.evaluate(pp["tracks"][0], REG[0], "strict")
pb = mt.evaluate(pp["tracks"][0], REG[0], "fast")
check("M14 策略影响评分", pa["score"] != pb["score"],
      f"strict {pa['score']} vs fast {pb['score']}")

# 复用加分：两个相同轨应选同一渲染器
reuse_plan = {"version": 1, "kind": "render-plan", "source": {}, "timeline": {},
              "issues": [], "digest": "x",
              "tracks": [json.loads(json.dumps(pp["tracks"][0])),
                         json.loads(json.dumps(pp["tracks"][0]))]}
reuse_plan["tracks"][1]["id"] = "P2"
job_reuse = mt.match_plan(reuse_plan, [REG[0], REG[1]], "balanced")
check("M15 复用已有渲染器",
      {t["renderer"] for t in job_reuse["tracks"]} == {"fake-piano"},
      str([t["renderer"] for t in job_reuse["tracks"]]))

# ══════════════════════════════════════════════════════════════════
# 4. 母带与报告
# ══════════════════════════════════════════════════════════════════
check("S01 纯器乐 → concert", job_p["master"]["profile"] == "concert",
      job_p["master"]["profile"])
check("S02 有人声 → song", job_v["master"]["profile"] == "song",
      job_v["master"]["profile"])
check("S03 人声场景有去齿音/混响设置",
      job_v["master"]["vocal"]["deess"] is True and
      job_v["master"]["vocal"]["reverb"] == "plate_short")
md = mt.report_markdown(vp, job_v)
check("S04 报告含阻塞章节", "阻塞项" in md and "segment_timing" in md)
check("S05 报告含门禁表", "audio.clip" in md and "vocal.f0" in md)
check("S06 报告章节连续编号", "## 1 " in md and "## 2 " in md and "## 7 " not in md)

# ══════════════════════════════════════════════════════════════════
fail = [r for r in R if not r[1]]
for name, ok_, detail in R:
    if not ok_:
        print(f"[FAIL] {name}  {detail}")
print("=" * 52)
print(f"共 {len(R)} 项：通过 {len(R) - len(fail)}，失败 {len(fail)}")
raise SystemExit(0 if not fail else 1)
