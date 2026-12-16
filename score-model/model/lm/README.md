# lm · B 阶段（causal language model）

> 输入 MS/S02 的 token 序列，做 next-token 预测。  
> 需要 PyTorch；当前环境未安装时只能跑数据层。

## 文件

| 文件 | 作用 |
|---|---|
| `data.py` | `.md` / `.s02` → token 序列 → 窗口；按作品切分 |
| `config.py` | 模型配置 |
| `model.py` | tiny causal Transformer（torch） |
| `train.py` | next-token 训练入口 |

## 数据

```python
from lm.data import load_pieces, windows, split_pieces
pieces = load_pieces(["a.md", "b.s02"])
w = windows(pieces[0].tokens, context=256, stride=1)
```

MS 通过 `ms_md.load` + `ms_to_s02.to_s02` 进入；`.s02` 直接读取。

## 训练

```bash
pip install torch
cd score-model/model
python -m lm.train --pieces ../score/samples/simple_melody.md --out weights/lm_v001 --context 128 --epochs 1
```

产物：

```text
weights/lm_v001/vocab.json
weights/lm_v001/perf_model.safetensors
weights/lm_v001/perf_model.config.json
weights/lm_v001/train_report.json
```

## 约定

- 按**作品**切 train/valid/test；
- 不改 `VOCAB_VERSION` 的前提下复用词表；
- 第一版只验证 loss 下降、checkpoint 可读写；
- 音乐质量不靠这一步判断。
