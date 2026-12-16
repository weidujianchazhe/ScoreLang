# -*- coding: utf-8 -*-
"""公开曲谱参照集抓取与导入（古典 + 二次元参考）。

来源与用途：
  · 古典钢琴 MIDI：`cheriell/ClassicalPianoMIDI-dataset`（piano-midi.de 镜像，公有领域作品）
  · 古典 MusicXML：`cuthbertLab/music21` 语料（公有领域）、`OpenScore/StringQuartets`（CC0）
  · 二次元参考：`AyHa1810/touhou-midi-collection`（同人改编 MIDI；**仅供本地分析，不重分发、不商用**）

纪律：
  · 不下发、不再分发任何第三方音频/曲谱；本脚本只落 `.md`（本项目自有格式）与来源清单；
  · 每首记录来源 URL、许可证/版权备注，写进 README。
"""
from __future__ import annotations

import io
import json
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ENGINE = Path(__file__).resolve().parent.parent.parent
WORK = ENGINE.parent / "references_public"
RAW = WORK / "_raw"
H = {"User-Agent": "Mozilla/5.0 (scorelang research)"}
MSCLI = ENGINE / "tools" / "mscli.py"


def fetch(url: str, dst: Path) -> bool:
    if dst.exists() and dst.stat().st_size > 0:
        return True
    try:
        req = urllib.request.Request(url, headers=H)
        data = urllib.request.urlopen(req, timeout=60).read()
        if not data:
            return False
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(data)
        return True
    except Exception as e:  # noqa: BLE001
        print(f"  下载失败 {url}: {str(e)[:80]}")
        return False


def unzip_mxl(src: Path, dst: Path) -> bool:
    try:
        with zipfile.ZipFile(src) as z:
            names = [n for n in z.namelist() if n.lower().endswith((".xml", ".musicxml"))]
            if not names:
                return False
            data = z.read(names[0])
        dst.write_bytes(data)
        return True
    except Exception as e:  # noqa: BLE001
        print(f"  解压失败 {src.name}: {str(e)[:60]}")
        return False


def run(*args) -> tuple:
    r = subprocess.run([sys.executable, "-B", str(MSCLI), *args],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def import_one(src: Path, out: Path, fmt: str) -> dict:
    if out.exists():
        return {"src": src.name, "ms": str(out), "ok": True, "skipped": True}
    code, log = run("import", str(src), "--format", fmt, "-o", str(out))
    if code != 0:
        return {"src": src.name, "ok": False, "reason": log.strip()[-160:]}
    vcode, vlog = run("validate", str(out))
    ok = vcode == 0
    return {"src": src.name, "ms": str(out), "ok": ok,
            "reason": "" if ok else vlog.strip()[-160:]}


PLAN = {
    "classical_piano": {
        "kind": "midi",
        "items": [
            ("Bach", "bach_846"), ("Bach", "bach_847"),
            ("Beethoven", "beethoven_opus10_1"), ("Beethoven", "beethoven_opus22_1"),
            ("Mozart", "mz_330_1"), ("Haydn", "haydn_33_1"),
            ("Schubert", "schub_d760_1"), ("Schumann", "scn15_7"),
            ("Debussy", "deb_clai"), ("Chopin", "chpn-p2"),
            ("Chopin", "chp_op18"), ("Rachmaninoff", "rac_op23_2"),
        ],
        "url": "https://raw.githubusercontent.com/cheriell/ClassicalPianoMIDI-dataset/main/midis/{}/{}.mid",
    },
    "classical_musicxml": {
        "kind": "mxl",
        "items": [
            "music21/corpus/bach/bwv1.6.mxl",
            "music21/corpus/beethoven/opus18no1/movement1.mxl",
            "music21/corpus/mozart/k155/movement1.mxl",
            "music21/corpus/haydn/opus1no1/movement1.mxl",
            "music21/corpus/schumann_robert",
        ],
        "url": "https://raw.githubusercontent.com/cuthbertLab/music21/master/{}",
    },
    "anime_ref": {
        "kind": "midi",
        "items": [],  # 运行时按仓库文件名挑选
        "url": "https://raw.githubusercontent.com/AyHa1810/touhou-midi-collection/main/{}",
    },
}


def main() -> int:
    results = []
    RAW.mkdir(parents=True, exist_ok=True)

    # 1) 古典钢琴 MIDI
    for composer, stem in PLAN["classical_piano"]["items"]:
        url = PLAN["classical_piano"]["url"].format(composer, stem)
        raw = RAW / f"{composer}_{stem}.mid"
        if not fetch(url, raw):
            results.append({"group": "classical_piano", "src": f"{composer}/{stem}",
                            "ok": False, "reason": "下载失败"})
            continue
        out = WORK / "classical" / f"{composer}_{stem}.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        r = import_one(raw, out, "midi")
        r.update(group="classical_piano", source=url,
                 note="公有领域作品（piano-midi.de 镜像）")
        results.append(r)

    # 2) 古典 MusicXML
    for rel in PLAN["classical_musicxml"]["items"]:
        if not rel.lower().endswith(".mxl"):
            continue
        url = PLAN["classical_musicxml"]["url"].format(rel)
        raw = RAW / Path(rel).name
        if not fetch(url, raw):
            results.append({"group": "classical_xml", "src": rel, "ok": False,
                            "reason": "下载失败"})
            continue
        xml = RAW / (raw.stem + ".musicxml")
        if not unzip_mxl(raw, xml):
            results.append({"group": "classical_xml", "src": rel, "ok": False,
                            "reason": "解压失败"})
            continue
        out = WORK / "classical" / f"{xml.stem}.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        r = import_one(xml, out, "musicxml")
        r.update(group="classical_xml", source=url,
                 note="music21 语料（公有领域作品）")
        results.append(r)

    # 3) 二次元参考（同人 MIDI，仅本地分析）
    api = ("https://api.github.com/repos/AyHa1810/touhou-midi-collection/"
           "git/trees/main?recursive=1")
    try:
        tree = json.loads(urllib.request.urlopen(
            urllib.request.Request(api, headers=H), timeout=60).read())
        files = [t["path"] for t in tree.get("tree", [])
                 if t["path"].lower().endswith(".mid")
                 and ("Piano Only" in t["path"] or "Piano" in t["path"])]
        files = files[:6]
    except Exception as e:  # noqa: BLE001
        print("  二次元清单获取失败:", str(e)[:80])
        files = []
    for rel in files:
        url = PLAN["anime_ref"]["url"].format(rel.replace(" ", "%20"))
        raw = RAW / f"anime_{Path(rel).name}"
        if not fetch(url, raw):
            results.append({"group": "anime_ref", "src": rel, "ok": False,
                            "reason": "下载失败"})
            continue
        safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in Path(rel).stem)[:40]
        out = WORK / "anime_ref" / f"{safe}.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        r = import_one(raw, out, "midi")
        r.update(group="anime_ref", source=url,
                 note="同人改编 MIDI，仅供本地分析，不重分发、不商用")
        results.append(r)

    ok = sum(1 for r in results if r.get("ok"))
    print(f"\n导入成功 {ok}/{len(results)}")
    for r in results:
        flag = "OK " if r.get("ok") else "FAIL"
        print(f"  [{flag}] {r.get('group')}/{r.get('src')}"
              + ("" if r.get("ok") else f"  {r.get('reason', '')}"))
    (WORK / "fetch_report.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
