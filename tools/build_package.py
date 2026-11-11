# -*- coding: utf-8 -*-
"""打包技能包：只带「技能能跑起来」的内容，产出干净 zip。

用法：
    python tools/build_package.py                      # → 发布包/github/ScoreLang-skill-<日期>-clean.zip
    python tools/build_package.py --out my.zip         # 指定输出
    python tools/build_package.py --with-audio         # 示例目录额外带 mp3
    python tools/build_package.py --dry-run            # 只打印清单，不落盘

打包口径（与 inbox/README.md 一致）：
  - 带：SKILL.md / README.md / score-model 全部源码与文档 / tools 包级工具
  - 带：inbox/README.md + 一个示例目录（示例目录 = 《未完成スコア》，含词与交付页）
  - 不带：缓存、构建产物、逐曲产出、参考曲库、外部声库、音频大文件

外部依赖（不在包内，README 已注明）：
  - OpenUtau / DiffSinger 声库「绮萱」/ nsf_hifigan 声码器 → tools/ds_render.py 需要
  - FluidSynth / sfizz + 采样库 → tools/midi_to_wav.py 需要
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # F:\output\ScoreLang
PREFIX = "ScoreLang"

# ── 打包内容 ───────────────────────────────────────────────
TOP_FILES = ["SKILL.md", "README.md"]
TREES = ["score-model", "tools"]
INBOX_KEEP = ["README.md"]          # inbox/ 下只保留这些
EXAMPLE_SRC = Path("inbox/未完成スコア")
EXAMPLE_DST = Path("inbox/示例目录")
# 示例只带「源码 + 交付页」：mid / mp3 / wav 都是可复现的产物，不进版本库
EXAMPLE_FILES = ["未完成スコア.md", "未完成スコア.html"]

EXAMPLE_README = """# 示例目录 · 《未完成スコア》

一份完整产出长什么样，看这里。

| 文件 | 是什么 |
|---|---|
| `未完成スコア.md` | MS 乐谱模型（源码）。七件编制 + `## 人声段` 里存着 371 个字的歌词 |
| `未完成スコア.html` | 自包含交付页：五线谱、段落图、逐小节密度、歌词、写作决策 |

**没带 mid / mp3 / wav** —— 它们是从 `.md` 复现出来的产物，不进版本库：

```bash
# 出 MIDI
python score-model/tools/mscli.py export 未完成スコア.md --midi out.mid
# 出音频（需要 FluidSynth 或 sfizz + 采样库）
python tools/midi_to_wav.py out.mid -o out.wav --engine auto --eq-warm --saturate
```

完整版（含音频）在本机 `inbox/未完成スコア/`。
"""

# 打包时直接写进 zip 的文本文件（源树里没有对应文件）
TEXT_FILES: dict[str, str] = {
    f"{EXAMPLE_DST.as_posix()}/README.md": EXAMPLE_README,
}

# ── 排除规则 ───────────────────────────────────────────────
SKIP_DIRS = {
    "__pycache__", ".pytest_cache", ".git", ".mypy_cache", ".ruff_cache",
    ".idea", ".vscode", "node_modules", "venv", ".venv",
    "cache", "output",              # score-model/cache、score-model/output 是产物目录
    "inbox",                        # score-model/inbox 是基线工作区（空的，且不含在包内）
}
SKIP_SUFFIX = {".pyc", ".pyo", ".pyd", ".orig", ".rej", ".bak", ".tmp"}
SKIP_NAMES = {".DS_Store", "Thumbs.db", ".gitignore", ".gitattributes"}
SKIP_EXT = {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac", ".png", ".jpg", ".jpeg", ".pdf"}

GITIGNORE = """# Python
__pycache__/
*.py[cod]
.pytest_cache/

# OS / editor
.DS_Store
Thumbs.db
.vscode/
.idea/

# 逐曲产出：只留 README 和示例目录
inbox/*
!inbox/README.md
!inbox/示例目录/

# local env
.env
.venv/
venv/
"""


def _iter_files(base: Path, keep_ext: set[str] | None = None):
    """遍历一棵目录，返回相对 ROOT 的路径；keep_ext 非 None 时只保留这些扩展名。"""
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for fn in sorted(filenames):
            if fn in SKIP_NAMES or Path(fn).suffix.lower() in SKIP_SUFFIX:
                continue
            p = Path(dirpath) / fn
            if keep_ext is not None and p.suffix.lower() not in keep_ext:
                continue
            yield p


def collect() -> list[tuple[Path | None, str]]:
    """收集 (源文件绝对路径 或 None, 包内相对路径)；None 表示内容在 TEXT_FILES 里。"""
    items: list[tuple[Path | None, str]] = []

    for name in TOP_FILES:
        p = ROOT / name
        if not p.exists():
            print(f"  ! 缺少顶层文件 {name}", file=sys.stderr)
            continue
        items.append((p, name))

    for tree in TREES:
        base = ROOT / tree
        if not base.exists():
            continue
        for p in _iter_files(base):
            rel = p.relative_to(ROOT).as_posix()
            # tools/ 与 score-model/ 下不放音频/图片大件（示例目录另算）
            items.append((p, rel))

    # inbox：只留 README + 一个示例目录
    for name in INBOX_KEEP:
        p = ROOT / "inbox" / name
        if p.exists():
            items.append((p, f"inbox/{name}"))

    if EXAMPLE_SRC.exists():
        for fn in EXAMPLE_FILES:
            p = EXAMPLE_SRC / fn
            if p.exists():
                items.append((p, f"{EXAMPLE_DST.as_posix()}/{fn}"))

    # 去重（保持顺序）
    seen: set[str] = set()
    out: list[tuple[Path | None, str]] = []
    for p, rel in items:
        if rel in seen:
            continue
        seen.add(rel)
        out.append((p, rel))
    return out


def build_manifest(items: list[tuple[Path | None, str]]) -> dict:
    return {
        "package": PREFIX,
        "created": datetime.now().isoformat(timespec="seconds"),
        "note": (
            "仅含技能包所需内容：源码 + 文档 + 测试 + 包级工具 + 一个示例产出。"
            "逐曲产出、参考曲库、缓存、构建产物、外部声库/采样库、"
            "音频与二进制产物（MIDI/WAV/MP3）均不打包。"
        ),
        "count": len(items) + len(TEXT_FILES),
        "files": [rel for _, rel in items] + sorted(TEXT_FILES),
    }


def publish(zip_path: Path, target: Path) -> int:
    """把包内容铺到 target（GitHub 仓库工作区），清掉旧文件但保留 .git。"""
    import shutil
    import zipfile

    target.mkdir(parents=True, exist_ok=True)
    keep = {".git"}
    for entry in target.iterdir():
        if entry.name in keep:
            continue
        if entry.is_dir():
            shutil.rmtree(entry)
        else:
            entry.unlink()

    with zipfile.ZipFile(zip_path) as z:
        for name in z.namelist():
            if name.endswith("/"):
                continue
            rel = name[len(PREFIX) + 1:] if name.startswith(PREFIX + "/") else name
            if not rel:
                continue
            dst = target / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(z.read(name))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="打包 ScoreLang 技能包")
    ap.add_argument("--out", help="输出 zip 路径")
    ap.add_argument("--dry-run", action="store_true", help="只打印清单")
    ap.add_argument("--publish", metavar="DIR",
                    help="同时把包内容铺到 DIR（GitHub 仓库工作区，保留 .git）")
    args = ap.parse_args()

    items = collect()
    if not items:
        print("没有收集到任何文件", file=sys.stderr)
        return 1

    total = sum(p.stat().st_size for p, _ in items if p is not None)
    print(f"收集 {len(items)} 个文件，原始 {total/1e6:.2f} MB")

    if args.dry_run:
        for _, rel in items:
            print("  ", rel)
        return 0

    if args.out:
        out = Path(args.out)
    else:
        day = datetime.now().strftime("%Y%m%d")
        out = ROOT / "发布包" / "github" / f"{PREFIX}-skill-{day}-clean.zip"
    out.parent.mkdir(parents=True, exist_ok=True)

    manifest = build_manifest(items)
    manifest_bytes = json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")

    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.writestr(f"{PREFIX}/PACKAGE_MANIFEST.json", manifest_bytes)
        z.writestr(f"{PREFIX}/.gitignore", GITIGNORE.encode("utf-8"))
        for p, rel in items:
            z.write(p, f"{PREFIX}/{rel}")
        for rel, text in TEXT_FILES.items():
            z.writestr(f"{PREFIX}/{rel}", text.encode("utf-8"))

    # ── 自检：解压到临时目录，核对清单与体积 ──
    with zipfile.ZipFile(out) as z:
        names = z.namelist()
        bad = z.testzip()
        if bad:
            print(f"压缩包损坏：{bad}", file=sys.stderr)
            return 1
        missing = [f for f in manifest["files"] if f"{PREFIX}/{f}" not in names]
        if missing:
            print(f"清单与实际不符，缺 {len(missing)} 项：{missing[:5]}", file=sys.stderr)
            return 1

    print(f"完成 → {out}")
    print(f"  条目 {len(zipfile.ZipFile(out).namelist())}  "
          f"压缩后 {out.stat().st_size/1e6:.2f} MB")

    if args.publish:
        publish(out, Path(args.publish))
        print(f"已铺到 → {args.publish}（.git 保留）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
