# features · C 阶段特征模型

> `feature_vector → quality / style / difficulty`。  
> 不依赖 B 的训练；可以先用 Ridge/MLP 做基线。

## 文件

| 文件 | 作用 |
|---|---|
| `dataset.py` | 从 `library/dataset.jsonl` + `.s02` 取 feature_vector 和标签 |
| `model.py` | Ridge 基线（标准化 + 闭式解） |
| `train.py` | 训练/切分/评估/权重保存 |

## 运行

```bash
cd score-model/model
python -m features.train \
  --library ../../library \
  --out weights/feature_v001 \
  --alpha 1.0
```

产物：

```text
weights/feature_v001/perf_model.safetensors
weights/feature_v001/perf_model.config.json
weights/feature_v001/train_report.json
```

## 当前限制

- `quality.overall` 是现有算法分，不是人耳分；
- 标签数量少；
- 只做基线，不把分数当审美真值；
- 真正特征模型可以换 MLP/GBDT，但接口不变。
