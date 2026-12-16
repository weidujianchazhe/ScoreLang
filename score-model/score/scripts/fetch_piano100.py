# -*- coding: utf-8 -*-
"""抓取"10 位钢琴作曲家 × 各 10 首代表作"= 100 首，导入为 `.md`。

来源：`cheriell/ClassicalPianoMIDI-dataset`（piano-midi.de 镜像，metadata.csv 有标题/时长）。
只落 `.md`（本项目格式）；原始 MIDI 放 `_raw/piano100/`，不再分发。
"""
from __future__ import annotations

import csv
import json
import subprocess
import sys
import urllib.request
from pathlib import Path

ENGINE = Path(__file__).resolve().parent.parent.parent
WORK = ENGINE.parent / "references_public"
RAW = WORK / "_raw" / "piano100"
OUT = WORK / "piano100"
MSCLI = ENGINE / "tools" / "mscli.py"
BASE = "https://raw.githubusercontent.com/cheriell/ClassicalPianoMIDI-dataset/main/"
H = {"User-Agent": "Mozilla/5.0 (scorelang research)"}

PICKS = {
    "Mozart": [
        "Sonata_No.11_A_major_KV_331_1",
        "Sonata_No.11_A_major_KV_331_3_Alla_Turca",
        "Sonata_No.16_C_major_Sonata_facile_KV_545_1",
        "Sonata_No.16_C_major_Sonata_facile_KV_545_2",
        "Sonata_No.16_C_major_Sonata_facile_KV_545_3",
        "Sonata_No.10_C_major_KV_330_1",
        "Sonata_No.12_F_major_KV_332_1",
        "Sonata_No.13_Bb_major_KV_333_1",
        "Sonata_No.17_Bb_major_KV_570_1",
        "Sonata_No.8_D_major_KV_311_1",
    ],
    "Beethoven": [
        "Sonata_No.14_C#_minor_Moonlight_Opus_27_2_1",
        "Sonata_No.14_C#_minor_Moonlight_Opus_27_2_2",
        "Sonata_No.14_C#_minor_Moonlight_Opus_27_2_3",
        "Sonata_No.8_C_minor_Opus_13_1",
        "Sonata_No.8_C_minor_Opus_13_2",
        "Sonata_No.8_C_minor_Opus_13_3",
        "Sonata_No.23_F_minor_Appassionata_Opus_57_1",
        "Sonata_No.21_C_major_Waldstein_Opus_53_1",
        "Sonata_No.26_Eb_major_Les_Adieux_Opus_81a_1",
        "For_Elise",
    ],
    "Chopin": [
        "Ballad_G_minor_Opus_23",
        "2_Nocturnes_Opus_27_1",
        "2_Nocturnes_Opus_27_2",
        "Etudes_Opus_10_12_Revolutionary",
        "Etudes_Opus_25_11_Winter_Wind",
        "Etudes_Opus_25_1_Harp_etude",
        "Grande_Valse_Brillante_Opus_18",
        "Preludes_Opus_28_15",
        "Preludes_Opus_28_4",
        "5_Mazurkas_Opus_7_1",
    ],
    "Schubert": [
        "Fantasia_C_major_Wanderer_D_760_Opus_15_1",
        "Fantasia_C_major_Wanderer_D_760_Opus_15_2",
        "Fantasia_C_major_Wanderer_D_760_Opus_15_3",
        "Fantasia_C_major_Wanderer_D_760_Opus_15_4",
        "6_Moments_musicaux_D_780_Opus_94_1",
        "6_Moments_musicaux_D_780_Opus_94_2",
        "6_Moments_musicaux_D_780_Opus_94_3",
        "6_Moments_musicaux_D_780_Opus_94_4",
        "6_Moments_musicaux_D_780_Opus_94_5",
        "6_Moments_musicaux_D_780_Opus_94_6",
    ],
    "Schumann": [
        "Scenes_From_Childhood_Opus_15_1_A_Tale_of_Distant_Lands",
        "Scenes_From_Childhood_Opus_15_2_Curious_Story",
        "Scenes_From_Childhood_Opus_15_7_Reverie",
        "Scenes_From_Childhood_Opus_15_9_On_the_Rocking_Horse",
        "Scenes_From_Childhood_Opus_15_11_Hobgoblin",
        "Scenes_From_Childhood_Opus_15_12_In_Slumberland",
        "Scenes_From_Childhood_Opus_15_13_The_Poet_speaks",
        "Kreisleriana_Opus_16_1",
        "Kreisleriana_Opus_16_2",
        "Kreisleriana_Opus_16_3",
    ],
    "Liszt": [
        "Grandes_Etudes_de_Paganini_3_La_campanella",
        "Grandes_Etudes_de_Paganini_1",
        "Grandes_Etudes_de_Paganini_2",
        "Grandes_Etudes_de_Paganini_4",
        "Grandes_Etudes_de_Paganini_5",
        "Grandes_Etudes_de_Paganini_6",
        "Love_dreams_3",
        "19_Hungarian_Rhapsodies_2",
        "19_Hungarian_Rhapsodies_12",
        "19_Hungarian_Rhapsodies_15_Rakoczy_March",
    ],
    "Brahms": [
        "Sonata_C_major_Opus_1_1", "Sonata_C_major_Opus_1_2",
        "Sonata_C_major_Opus_1_3", "Sonata_C_major_Opus_1_4",
        "7_Fantasia_Opus_116_2", "7_Fantasia_Opus_116_5",
        "7_Fantasia_Opus_116_6", "3_Intermezzi_Opus_117_1",
        "3_Intermezzi_Opus_117_2", "4_Piano_pieces_Opus_119_Rhapsodie",
    ],
    "Rachmaninoff": [
        "Prelude_C#_minor_Opus_3_2", "10_Preludes_Opus_23_2",
        "10_Preludes_Opus_23_3", "10_Preludes_Opus_23_5",
        "10_Preludes_Opus_23_7", "13_Preludes_Opus_32_1",
        "13_Preludes_Opus_32_13", "8_Etudes-tableaux_Opus_33_5",
        "8_Etudes-tableaux_Opus_33_6", "8_Etudes-tableaux_Opus_33_8",
    ],
    "Debussy": [
        "Suite_bergamasque_Prelude", "Suite_bergamasque_Menuet",
        "Suite_bergamasque_Clair_de_Lune", "Suite_bergamasque_Passepied",
        "Children's_Corner_I._Doctor_Gradus_ad_Parnassum",
        "Children's_Corner_Jimbo's_Lullaby",
        "Children's_Corner_Serenade_of_the_Doll",
        "Children's_Corner_The_snow_is_dancing",
        "Children's_Corner_The_little_Shepherd",
        "Children's_Corner_Golli's_cake_walk",
    ],
    "Mendelssohn": [
        "Songs_withoug_Words_Book_1_Opus_19_1",
        "Songs_withoug_Words_Book_1_Opus_19_2",
        "Songs_withoug_Words_Book_1_Opus_19_3",
        "Songs_withoug_Words_Book_1_Opus_19_4",
        "Songs_withoug_Words_Book_1_Opus_19_5",
        "Songs_withoug_Words_Book_1_Opus_19_6_Venetian_Gondola_Song",
        "Songs_withoug_Words_Book_2_Opus_30_1",
        "Songs_withoug_Words_Book_2_Opus_30_2",
        "Songs_withoug_Words_Book_2_Opus_30_3",
        "Songs_withoug_Words_Book_4_Opus_53_5_Folk_song",
    ],
}


def run(*args) -> tuple:
    r = subprocess.run([sys.executable, "-B", str(MSCLI), *args],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def main() -> int:
    RAW.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    meta = list(csv.DictReader(open(WORK / "_raw" / "metadata.csv", encoding="utf-8")))
    idx = {(r["composer"], r["title"]): r for r in meta}

    manifest, results = [], []
    for composer, titles in PICKS.items():
        for title in titles:
            rec = idx.get((composer, title))
            if not rec:
                results.append({"composer": composer, "title": title, "ok": False,
                                "reason": "metadata 里没有"})
                continue
            midi_rel = rec["midi"]
            raw = RAW / Path(midi_rel).name
            if not raw.exists():
                try:
                    data = urllib.request.urlopen(
                        urllib.request.Request(BASE + midi_rel, headers=H), timeout=60).read()
                    raw.write_bytes(data)
                except Exception as e:  # noqa: BLE001
                    results.append({"composer": composer, "title": title, "ok": False,
                                    "reason": f"下载失败 {str(e)[:50]}"})
                    continue
            safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in title)[:60]
            out = OUT / f"{composer}_{safe}.md"
            if not out.exists():
                code, log = run("import", str(raw), "--format", "midi", "-o", str(out))
                if code != 0:
                    results.append({"composer": composer, "title": title, "ok": False,
                                    "reason": log.strip()[-120:]})
                    continue
            vcode, vlog = run("validate", str(out))
            ok = vcode == 0
            results.append({"composer": composer, "title": title, "ok": ok,
                            "ms": str(out), "duration_min": round(float(rec["duration"]) / 60, 1),
                            "reason": "" if ok else vlog.strip()[-120:]})
            if ok:
                manifest.append({"composer": composer, "title": title,
                                 "source": BASE + midi_rel,
                                 "duration_min": round(float(rec["duration"]) / 60, 1),
                                 "ms": out.name})

    (WORK / "piano100_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    ok = sum(1 for r in results if r["ok"])
    print(f"导入成功 {ok}/{len(results)}")
    by = {}
    for r in results:
        by.setdefault(r["composer"], [0, 0])
        by[r["composer"]][0 if r["ok"] else 1] += 1
    for c, (a, b) in by.items():
        print(f"  {c:14s} 成功 {a} · 失败 {b}")
    fails = [r for r in results if not r["ok"]]
    for f in fails[:10]:
        print(f"  FAIL {f['composer']} / {f['title']}: {f['reason']}")
    return 0 if not fails else 1


if __name__ == "__main__":
    raise SystemExit(main())
