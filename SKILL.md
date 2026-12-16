---
name: score-model
description: ScoreLang 乐谱数学模型与工具链（2.0-foundation + Model Layer）：用 .md/.py 写 MS 1.0，校验、渲染、导出 PDF/MIDI/WAV/MD；S02 提供结构/技法/形状特征；模型层包含 tokenizer v3、因果 LM、A/B Agent、critic、S02 adapter、多尺度头和技法头。Use when 用户说“写谱”“作曲”“MS 模型”“.md 写谱”“S02”“特征向量”“训练/评估”“A/B 模型”。Do NOT use for 直接写 ABC 作为主格式（ABC 仅可导入）、音频母带处理。
---

# ScoreLang · 技能入口

> 本页在技能包根；路径相对包根。命令示例默认在 `score-model/` 目录执行。
> 先读 `score-model/START_HERE.md`（5 分钟），再按下面流程走。
> 这里只做路由，不重复规范正文。

## 0. 版本边界

- **MS 1.0**：事实层，稳定；写作只用 `.md` / `.py`。
- **S02 基础层**：结构/技巧/形状/特征向量；只给测量，不给“好听分”。
- **权重层**：`lm_v003` 为旧基线；A/B v004（`lm_A_v001` / `lm_B_v001`）训练进行中；C、S02 adapter、多尺度头和技法头为独立本地权重。
- **数据层**：真实 1493 首 + 合成技法片段 275 首保存在本机 `library/`，不随源码仓库分发。
- **S03 承诺账本**：可选实验层，不属于基础路径。
- **语言/人声**：实现移到 `score-model/extras/vocal_lang/`，不进入默认包；`ms.vocal.available()` 仍为 False，接口保留。
- 旧 S02 语义评分、旧 S03 文档不进入本版本入口；不要按旧版理解。

## 1. 先读（都不需要运行脚本）

| 文档 | 用途 |
|---|---|
| `score-model/START_HERE.md` | 5 分钟认识工程 |
| `score-model/docs/reference/速查卡.md` | 一页版：乐器/奏法/装饰音/约束 |
| `score-model/docs/reference/写作前必读.md` | 阅读顺序 |
| `score-model/docs/spec/写作手册.md` | `.md` / `.py` 两种写法、保存/加载 |
| `score-model/docs/reference/乐器速查.md` | 可选乐器、音域、踏板、奏法、装饰音 |
| `score-model/docs/reference/演奏语义对照.md` | 语义名 → 实际实现（奏法/装饰音/动作/曲线） |

## 2. 写谱：只有两种入口

### A. `.md` 文档（标签式）

```markdown
# 曲名
- BPM: 87
- Meter: 4/4

## 乐器
- 1: piano

## 乐谱
```notes
[n1] 1: C5 @0+1 mf
[n2] 1: E5 @1+1
```

## 动作
- turn: n2 retrigger
- pedal: 1 sustain 0 2
```

```python
import ms, ms_md
song = ms_md.compile_song(open("piece.md").read())
song.export_png("piece.png", bars_per_page=4)
```

### B. `.py` 脚本（DSL）

```python
g = ms.start(bpm=87, instruments=[{"type": "piano"}])
n1 = g.note(1, "C5", beat=0, beats=1, level="mf")
n2 = g.note(1, "E5", beat=1, beats=1)
g.turn(n2, "retrigger")
song = g.finish()
song.save_md("piece.md")
```

## 3. 写之前/之后的自检

```python
ms_md.lint(text)            # 行号级预检
ms_md.loads_authoring(text) # 编译 + V1–V19
ms.export_check(spec)       # 导出前门禁
ms.report(song)             # 结构/演奏测量
```

## 4. 交付：四件套

以后默认交付 **PDF + MID + MD + WAV**：

```python
song.save_delivery("out", "piece")
# 生成：
#   out/piece.md    MS 乐谱模型（源码）
#   out/piece.pdf   五线谱 PDF（矢量）
#   out/piece.mid   MIDI
#   out/piece.wav   渲染音频
```

也可单独导出：

```python
song.save_md("x.md")
song.export_pdf("x.pdf")
song.export_midi()          # bytes
song.export_wav("x.wav")
```

- 交付默认四件套；PNG 仅作预览，可选；
- ABC 只用于导入（`score-model/importers/abc2ms.py`），不作为交付格式。

## 5. S02 基础层与特征向量

```python
import s02_api
p = s02_api.payload("piece.s02")
# p["structure"]  边界候选/周期/残差
# p["technique"]  和弦/琶音/音阶/单线条/手交叉…
# p["shape"]      形状特征 + energy 分量
# p["feature_vector"] 固定顺序，供学习权重
```

- S02 **不是**语义层，也不是权重；它是确定性测量层；
- `feature_schema["version"]` 与 `feature_vector` 顺序是训练接口；
- `style/preference` 仍为 `None`，没有训练数据时不伪造；
- 旧 `.s02` / `.s02x` 只作兼容/缓存；新数据以 MS + S02 基础层为准。

## 6. 渲染（先计划，再匹配，后出声）

先把曲谱变成与引擎无关的渲染计划，再决定每条轨交给谁：

```bash
python tools/render_plan.py song.md --out inbox/song --explain
python tools/render_plan.py --list-renderers
```

- 结论只有 `ok / degraded / blocked`；**降级逐条留痕，阻塞给出原因**，不静默丢要求。
- 输出 `*.renderplan.json`（要听见什么）、`*.renderjob.json`（谁来做、命令模板、母带目标）、
  `*.render-report.md`（人读）。
- 能力表可扩展：`score-model/render/renderers.local.json`，同 id 覆盖。
- 设计细节与门禁：`score-model/docs/spec/渲染方案.md`。
- **产出一律写 `inbox/<曲名>/`**：工程区不放 `out/`，散落的 wav/mp3 会被结构门禁拦下。

### 6.1 纯乐器

```bash
python tools/render_plan.py song.md --out inbox/song --emit-midi --bpm 96
```

- 钢琴 → sfizz + Salamander；多乐器/鼓组 → FluidSynth + Arachno。
- **FluidSynth 的 `-g` 要留余量**：14 轨编制用 0.9 实测削波，0.6 才干净。
- 采样钢琴直出很轻（约 −9.7 dBFS），母带抬 8~9 dB 是正常的。

### 6.2 人声 / 语言（可选扩展）

- 当前版本以**纯器乐**为主；
- 语言字典、人声合成、相关工具已移到 `score-model/extras/vocal_lang/`，**不进入默认包**；
- 核心接口保留：`ms.vocal.available()` 返回 `False`，`write_vocal()` 仍可写段结构；
- 等语言渲染具备条件时，再从 extras 接入。

## 7. 边界

- **不把 ABC 当写谱主路径**；ABC 只通过 `score-model/importers/abc2ms.py` 导入；
- 模型/校验/S02 分层不要混：换算只在写谱层做，计算只吃数值。

## 8. 参考

- 模型权威：`score-model/docs/spec/数学乐谱规范.md`
- 演奏/记谱：`score-model/docs/spec/演奏与记谱.md`
- S02 基础层：`score-model/docs/spec/S02基础层.md`
- 边界契约：`score-model/docs/spec/边界与契约.md`
- API/工具：`score-model/docs/spec/API与工具.md`
- 版本：`VERSION.md`
