# 谱语 · ScoreLang 2.0-foundation + Model Layer

> 状态：基础层 + 模型层源码快照；训练/数据快照以本机 `library/` 为准，不随源码仓库分发。当前快照标签：`v2026.12.17`。

## 已冻结

- **MS 1.0**：符号事实层，字段/单位/校验/格式按 `score-model/docs/spec/数学乐谱规范.md`。
- **写作**：`.md` / `.py` 两种入口；`.ms` 只读兼容。
- **S02 基础层**：结构信号、技巧测量、形状/能量分量、固定特征向量；不给“好听分”。
- **tokenizer v3**：scope / completeness / end_reason、part / player_count / role、technique 条件 token。
- **长曲训练**：Work/Movement/Section 分层与 `--long-mode` 分段。

## 模型层状态

| 模块 | 状态 |
|---|---|
| B 生成器 `lm_v003` | 旧 tokenizer 基线 |
| B 当前 v004 A/B | `lm_A_v001` / `lm_B_v001` 训练进行中 |
| C 特征评分器 | `feature_v001` 旧基线 |
| S02 adapter | `s02_adapter_v001` |
| S02 多尺度头 | `s02_multiscale_v002` |
| 技法多标签头 | `technique_head_v001` |
| 多 Agent 联合训练 | 未开始 |

## 已知边界

- 真实数据 1493 首，target instrument 覆盖 49/112；缺失类型仍受数据源限制。
- 合成技法片段 275 首、31 种乐器；`guqin` 因 MS 预留乐器校验跳过。
- `player_count` / `role` 仍存在默认值或 `unknown`，不是完整真实标注。
- 当前 A/B 权重、`library/` 数据、训练日志不进入源码仓库。

## 版本边界

| 层 | 状态 |
|---|---|
| MS 1.0 | 权威事实，稳定 |
| S02 基础层 | 已实现，确定性测量 |
| 模型层 | 源码、tokenizer、训练入口已实现；权重本地保存 |
| S03 语义账本 | 可选实验 |
