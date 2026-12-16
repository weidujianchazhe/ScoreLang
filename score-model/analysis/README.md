# analysis · S02 共享分析层

> 顶层共享层：写谱（score）和训练（model）都用它。  
> 它不拥有写谱、不拥有权重，只做确定性测量。

## 谁用它

```
MS 事实
   ↓
analysis（S02 测量：structure / technique / shape / feature_vector）
   ↓                  ↓
score（写谱诊断）      model（训练 / 权重）
```

## 核心接口

```python
import s02_api
p = s02_api.payload(score_or_s02)

p["structure"]       # 边界/周期/残差
p["technique"]       # 和弦/琶音/音阶/技巧
p["shape"]           # 形状 / energy 分量
p["feature_vector"]  # 固定顺序，给 model
```

## 内容

| 文件 | 作用 |
|---|---|
| `s02_structure.py` | 自相似 novelty / 残差 / FFT 周期 |
| `s02_technique.py` | 和弦 / 琶音 / 音阶 / 单线条 / 手交叉 |
| `s02_shape.py` | 密度/音区/力度曲线形状 |
| `s02_features.py` | 固定 `FEATURE_NAMES` |
| `s02_api.py` | payload 组装 |
| `s02_probe / measures / relation / ...` | 细粒度测量与比较工具 |

## 纪律

- 不 import `score`；
- 不 import `model`；
- 不给“好听分”，不替代权重；
- 权重训练只读取 `feature_vector`，不复制测量逻辑。
