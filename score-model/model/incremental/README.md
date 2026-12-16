# incremental · 增量学习骨架

> 当前不训练模型；先定“怎么增量、怎么不忘、怎么纠正”的规则。

## 核心原则

1. **共享层冻结**：不因新风格覆盖旧风格。
2. **稀疏分类激活**：按风格/难度只激活 top-k 专家，只更新激活专家。
3. **好样本保护**：每类保留好样本，不因一次更新被删。
4. **坏样本纠正**：坏样本进入纠正池，权重更高，但不覆盖好样本。
5. **晋升门禁**：新版本在旧类别回归超过阈值时拒绝晋升，保留旧 checkpoint。
6. **版本可回滚**：每次更新一个版本，失败可回退。

## 模块

| 文件 | 作用 |
|---|---|
| `categories.py` | 类别注册：style / difficulty / source |
| `memory.py` | 每类好样本 + 坏样本纠正池 |
| `gate.py` | 稀疏 top-k 专家激活 |
| `routing.py` | 置信度 / 新颖性 / defer / 新专家 |
| `trainer.py` | 更新计划 + 回归门禁 + 纠正准入 |

## 数据记录建议

```json
{
  "key": "piece-001",
  "category": "style:classical",
  "features": [0.1, 0.2],
  "target": 0.8,
  "good": true,
  "weight": 1.0
}
```

## 更新流程

```
新批次
 → 分类
 → 激活 top-k 专家
 → 冻结共享层
 → 混入每类好样本（replay）
 → 混入坏样本纠正
 → 训练候选版本
 → 旧类别回归测试
 → 通过才晋升；否则回滚
```

## 混合风格

一首曲子可以同时属于多个类别，不是硬切：

```python
ex = Exemplar(
    key="piece-001",
    category="style:classical",
    categories={"style:classical": 0.6, "style:jazz": 0.4},
    features=x,
    good=True,
)
```

- `SparseGate.activate(x, prior=...)` 会把类别先验加到门控 logits；
- 仍然只激活 top-k 专家，但激活权重是 softmax 混合；
- 一首 60% 古典 / 40% 爵士的曲子，输出是两类专家的加权和；
- 新风格只是新增专家，旧专家不动。

## 多乐器 / 多风格：不要按组合建专家

不要建：

```text
style:classical+piano+strings
style:pop+synth+drums
...
```

组合会爆炸。按**因子**拆：

```text
style:       classical / pop / rock / jazz / modern
instrument:  piano / strings / winds / brass / percussion / synth / band
texture:     solo / chamber / orchestral / dense
```

每首歌给每个因子一组权重：

```json
{
  "style": {"classical": 0.5, "rock": 0.3, "pop": 0.2},
  "instrument": {"piano": 0.6, "strings": 0.3, "synth": 0.1}
}
```

门控可以：

- 一个统一门控，专家 ID 带因子前缀；
- 或每个因子一个门控，最后把激活的适配器相加。

输出是：

```text
shared backbone
  + Σ style_weight_i × style_adapter_i
  + Σ inst_weight_j  × instrument_adapter_j
```

不是“选一个风格专家”。混合风格就是多个适配器的加权和。

### 段落级

一首歌的前奏、主歌、副歌可以有不同的风格/织体权重。  
不要强行给整首歌一个硬标签；用**段落级路由 + 歌曲级聚合**。

### 新组合

- 新风格：加一个 style adapter；
- 新乐器编制：加一个 instrument adapter；
- 罕见组合：靠因子组合泛化，不专门建组合专家；
- 只有某个融合反复出现，才加 `fusion` 专家。

## 路由门禁

```python
router = PrototypeRouter(gate)
router.add_prototype(expert_id, prototype_features)
decision = router.decide(features, prior=style_prior)
```

动作：

| 条件 | 动作 |
|---|---|
| 离原型太远 | `new_expert`，不更新旧专家 |
| 置信度低 | `defer`，进待审 |
| 置信度中 | `mixed_update`，混合更新 |
| 置信度高 | `update`，更新激活专家 |

## 纠正准入

```python
correction_allowed(Correction(
    key="piece-002",
    category="style:pop",
    source="pair",          # human / pair / rule / auto
    confidence=0.9,
    has_positive_target=True,
))
```

`auto` 或低置信只进待审；只有“坏样本 + 好目标”才允许学成好。

## 与 B/C 的关系

- B（语言模型）：按风格/作曲家/时期分专家或 adapter；
- C（特征模型）：按风格分打分头，共享特征标准化；
- 偏好模型：也按类别分组，避免一个风格覆盖另一个。
