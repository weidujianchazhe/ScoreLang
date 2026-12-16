# -*- coding: utf-8 -*-
"""抓取可访问的二次元/游戏风 MIDI（WindSong 曲库，jsDelivr CDN），导入为 .md。

注意：这些是**二次元风格的歌曲改编**（东方/初音/YOASOBI/久石让/LoveLive 等），
**不是米哈游 OST**——米哈游曲谱在可访问源里没找到（见 README 记录）。
"""
from __future__ import annotations

import json
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ENGINE = Path(__file__).resolve().parent.parent.parent
WORK = ENGINE.parent / "references_public"
RAW = WORK / "_raw" / "anime_game"
OUT = WORK / "anime_game_ref"
MSCLI = ENGINE / "tools" / "mscli.py"
REPO = "luern0313/WindSong-Lyre-Genshin-Impact@1.1.0"
BASE = f"https://cdn.jsdelivr.net/gh/{REPO}"
H = {"User-Agent": "Mozilla/5.0"}


def run(*args) -> tuple:
    r = subprocess.run([sys.executable, "-B", str(MSCLI), *args],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def main() -> int:
    RAW.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    data = json.loads(urllib.request.urlopen(urllib.request.Request(
        "https://data.jsdelivr.com/v1/packages/gh/" + REPO + "?structure=flat",
        headers=H), timeout=60).read())
    mids = [f["name"] for f in data["files"] if f["name"].lower().endswith(".mid")]
    print(f"仓库 {REPO}：{len(mids)} 个 MIDI")
    manifest, ok = [], 0
    for rel in mids:
        name = Path(rel).name
        raw = RAW / name
        if not raw.exists():
            url = BASE + urllib.parse.quote(rel)
            try:
                raw.write_bytes(urllib.request.urlopen(
                    urllib.request.Request(url, headers=H), timeout=60).read())
            except Exception as e:  # noqa: BLE001
                print(f"  下载失败 {name}: {str(e)[:50]}")
                continue
        safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in Path(name).stem)[:50]
        out = OUT / f"{safe}.md"
        if not out.exists():
            code, log = run("import", str(raw), "--format", "midi", "-o", str(out))
            if code != 0:
                print(f"  导入失败 {name}: {log.strip()[-90:]}")
                continue
        vcode, _ = run("validate", str(out))
        if vcode == 0:
            ok += 1
            manifest.append({"title": Path(name).stem, "source": BASE + urllib.parse.quote(rel),
                             "ms": out.name, "note": "二次元歌曲改编（非米哈游 OST）"})
    (WORK / "anime_game_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"导入成功 {ok}/{len(mids)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
