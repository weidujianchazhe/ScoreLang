# pipeline · 无训练管线

这些层不需要真实训练就能先做通：

| 文件 | 作用 |
|---|---|
| `records.py` | JSONL 记录契约、校验 |
| `split.py` | 按作品切分，防泄漏 |
| `experts.py` | 专家参数容器、冻结、混合前向 |
| `version_store.py` | 候选 / 晋升 / 回滚 |
| `metrics.py` | MAE / Spearman / pairwise |
| `preference.py` | 偏好对契约、BT loss / 准确率 |
| `engine.py` | 记录 → 路由 → 计划 → 候选 → 评估 → 晋升 |

## 现在能做什么

```python
p = Pipeline(dim=8, n_experts=4)
p.ingest(records)
y, decision = p.predict(features)
p.evaluate(valid)
p.snapshot("v001")
p.promote("v001")
```

不训练也能验证：

- 数据结构是否对；
- 切分是否泄漏；
- 冻结/混合前向是否工作；
- 候选保存/晋升/回滚是否工作；
- 指标接口是否工作。

## 还不能做什么

- 真实梯度更新；
- 学习门控；
- 真实 Transformer / 特征模型；
- 偏好优化。

这些需要模型本体和训练循环。
