# 谱语 · ScoreLang 2.0-foundation + Model Layer

> 整个 `F:\output\ScoreLang` 是技能包；`score-model/` 是包内工程本体。
> 平台入口：[`SKILL.md`](SKILL.md)；版本边界：[`VERSION.md`](VERSION.md)；工程总览：[`score-model/START_HERE.md`](score-model/START_HERE.md)。

## 当前内容

| 路径 | 是什么 |
|---|---|
| `SKILL.md` | 平台技能入口（只做路由） |
| `VERSION.md` | 版本边界：MS、S02、权重层与训练状态 |
| `score-model/score/` | MS 1.0、写作、校验、渲染、音频、导入器 |
| `score-model/analysis/` | S02 基础层与共享分析 |
| `score-model/model/` | tokenizer、因果 LM、A/B Agent、critic、特征头、技法头、S02 adapter |
| `score-model/tests/` | 回归测试与 fixture |
| `tools/` | 包级工具 |
| `inbox/` | 本地产出区；GitHub 只保留 README 与示例 |

## 模型层当前状态

```text
MS 1.0 / S02 基础层：稳定
B 基线：lm_v003（旧 tokenizer 基线，保留）
B v004：A/B 差异化训练进行中（lm_A_v001 / lm_B_v001）
C 特征评分器：feature_v001（旧基线）
S02 adapter：s02_adapter_v001
S02 多尺度头：s02_multiscale_v002
技法多标签头：technique_head_v001
```

A/B 是两个独立的 Agent 实例，共享 B 基础生成器；权重文件、数据、训练日志不随源码仓库发布。
当前离线语料与合成技法片段保存在本机 `library/`，不纳入 GitHub。

## 入口

```text
平台/外部 AI
   → SKILL.md
     → score-model/START_HERE.md
       → score-model/docs/reference/速查卡.md
         → score-model/docs/spec/写作手册.md
           → 写 .md / .py → 校验 → 导出 → S02 / 模型层
```

## 交付

默认四件套：**PDF + MID + MD + WAV**（`song.save_delivery(...)`）；  
PNG 仅预览；ABC 仅导入，不交付。

## 边界

- 源码仓库不包含 `library/` 数据、`.safetensors` 权重、训练日志和逐曲产出。
- 合成技法片段标记为 `synthetic=true`，与真实 PDMX 数据分目录保存。
- 当前 `player_count`/`role` 有默认值或 `unknown` 的情况，不能当作完整真实标注。
