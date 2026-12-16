# style · 弱标签 / 聚类 / 命名 / 自适应匹配

## 训练前可做

```text
确定性多视图特征
 → 标准化/拼接
 → k-means
 → soft assignment
 → 代表样本
 → 候选命名
 → taxonomy v0
```

## 文件

| 文件 | 作用 |
|---|---|
| `features.py` | 多视图标准化/加权/拼接、PCA |
| `cluster.py` | k-means、soft assignment、稳定性 |
| `naming.py` | 候选命名、别名解析 |
| `llm_naming.py` | 大模型命名：证据构造 / JSON 校验 / 回退 |
| `taxonomy.py` | 簇表、保存/加载、旧→新贪心匹配 |
| `adaptive.py` | 新聚类结果自动迁移旧名称/别名 |

## 大模型命名

```python
namer = LLMNamer(call_llm)
namer.apply(taxonomy, evidences)
```

- 只把簇级证据交给模型：top_features / 代表曲目 / 统计；
- 要求 JSON：name / aliases / description / confidence / evidence；
- 校验 cluster_id、置信度、字段；
- 失败或低置信 → 回退到 `candidate_name()`；
- 模型不能直接改簇心，只能写名称/别名。

## 约定

- `cluster_id` 是稳定主键；
- 名称是别名，可改；
- 未匹配的新簇保留新 ID；
- 旧簇不删除，只归档；
- 命名需要簇级人工确认。
