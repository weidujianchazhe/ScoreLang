# -*- coding: utf-8 -*-
"""批量抓取 Mutopia（公有领域/CC）MIDI → 导入为 .md → 校验。

用法：python scripts/fetch_mutopia.py [数量]
"""
from __future__ import annotations

import concurrent.futures
import subprocess
import sys
import urllib.request
from pathlib import Path

ENGINE = Path(__file__).resolve().parent.parent.parent
WORK = ENGINE.parent / "references_public"
RAW = WORK / "_raw" / "mutopia"
OUT = WORK / "mutopia"
MSCLI = ENGINE / "tools" / "mscli.py"
LIST = Path(__file__).resolve().parent / "mutopia_midis.txt"   # 清单放 scripts/ 下，可搬走
H = {"User-Agent": "Mozilla/5.0 (scorelang research)"}


def fetch(url: str, dst: Path) -> bool:
    if dst.exists() and dst.stat().st_size > 0:
        return True
    for _ in range(3):
        try:
            dst.write_bytes(urllib.request.urlopen(
                urllib.request.Request(url, headers=H), timeout=90).read())
            return True
        except Exception:
            continue
    return False


def run(*args) -> tuple:
    r = subprocess.run([sys.executable, "-B", str(MSCLI), *args],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def one(row: str) -> dict:
    comp, op, name, url = row.rstrip("\n").split("\t")
    raw = RAW / name
    if not fetch(url, raw):
        return {"composer": comp, "opus": op, "ok": False, "reason": "下载失败"}
    out = OUT / f"{comp}_{op}.md"
    if not out.exists():
        code, log = run("import", str(raw), "--format", "midi", "-o", str(out))
        if code != 0:
            return {"composer": comp, "opus": op, "ok": False,
                    "reason": log.strip()[-110:]}
    vcode, vlog = run("validate", str(out))
    return {"composer": comp, "opus": op, "ok": vcode == 0,
            "ms": out.name, "source": url,
            "reason": "" if vcode == 0 else vlog.strip()[-110:]}


def main() -> int:
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 400
    if not LIST.exists():
        print(f"缺清单 {LIST}（每行：作曲家\\t作品目录\\t文件名\\tURL）")
        return 2
    RAW.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    rows = [r for r in LIST.read_text(encoding="utf-8").splitlines() if r.strip()][:limit]
    print(f"待处理 {len(rows)} 首（Mutopia，公有领域/CC）")
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
        for i, res in enumerate(ex.map(one, rows), 1):
            results.append(res)
            if i % 50 == 0:
                print(f"  {i}/{len(rows)} …")
    ok = [r for r in results if r["ok"]]
    fails = [r for r in results if not r["ok"]]
    print(f"导入成功 {len(ok)}/{len(results)}")
    if fails:
        print("失败样例：")
        for f in fails[:8]:
            print(f"  {f['composer']}/{f['opus']}: {f['reason'][:90]}")
    import json
    (WORK / "mutopia_manifest.json").write_text(
        json.dumps(ok, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
