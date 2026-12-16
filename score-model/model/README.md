# 权重层（model）

> 这一层负责：**词表 → 训练 → 权重**。  
> 它不拥有 S02 测量；测量在顶层 `analysis/`，score 和 model 共用。

## 包含

| 位置 | 内容 |
|---|---|
| `tokenizer.py` | MS/S02 事件 → token；`Vocab` 构建/保存 |
| `weights.py` | safetensors + `*.config.json` 格式 |
| `train.py` | 最小 next-token bigram 训练闭环 |
| `lm/` | B 阶段：MS/S02 → token 窗口 → causal Transformer |
| `features/` | C 阶段：feature_vector → 质量/风格基线 |
| `agent/` | 双 Agent：写/评/互评/共识/分歧/塌缩监控 |
| `agents/` | A/B 独立目录：配置、状态、占位权重 |
| `style/` | 弱标签：聚类 / 命名 / 自适应匹配 |
| `incremental/` | 增量学习：分类 / 记忆 / 稀疏门 / 回归门禁 |
| `pipeline/` | 无训练管线：记录/切分/专家/版本/指标/偏好契约 |
| `weights/` | C 基线与通用权重目录；A/B 权重在 `agents/<id>/weights/` |

## 依赖方向

```
analysis（S02 测量 / feature_vector）
        ↓
model（词表 → 训练 → 权重）
```

`model` 不依赖 `score`，也不反向被 `score` 依赖。

## 两层接口

### 事件模型

```python
from tokenizer import tokenize, Vocab
seq = tokenize(score_v02)
v = Vocab.build([seq])
ids = v.encode(seq)
```

### 特征模型

```python
p = s02_api.payload(path)          # 从 analysis 读
x = p["feature_vector"]
```

规则：

- 按**作品**切分 train/valid/test；
- 不改 `FEATURE_NAMES` 顺序，新增特征升版本；
- `style/preference` 没有标签时保持 `None`。

## 训练范式

1. **A 词表/分词**：事件 token，固定 `VOCAB_VERSION`；
2. **B 语言模型预训练**：next-token（当前 bigram 基线）；
3. **C 特征模型**：`feature_vector` → quality/style；
4. **D 偏好**：成对比较（后续）。

## 状态

| 文件 | 状态 |
|---|---|
| `tokenizer.py` | 已实现，11 项测试 |
| `weights.py` | 已实现，safetensors 格式 |
| `train.py` | bigram 基线已跑通 |
| `weights/perf_model.safetensors` | **未生成** |
| Transformer / 偏好模型 | 未开始 |
