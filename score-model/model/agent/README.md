# agent · 双 Agent 骨架

> 两个完整 Agent：都能写（有生成器时）、都能评、能互评、能评外部曲子。  
> 共识学习；分歧保留并待审；监控塌缩。

## 文件

| 文件 | 作用 |
|---|---|
| `critic.py` | 线性评分头，可复制 |
| `agent.py` | `MusicAgent`：generator + critic + experts |
| `peer.py` | 双 Agent 互评循环 |
| `joint.py` | 联合训练骨架：共识更新 / 分歧待审 / 交替 |
| `diversity.py` | 相关性 / 分歧率 / 塌缩检测 |

## 使用

```python
from agent.agent import MusicAgent, AgentConfig
from agent.critic import LinearCritic
from agent.peer import PeerLoop

a = MusicAgent(AgentConfig("A", 8, 4, seed=1), critic=LinearCritic(...))
b = a.clone("B")
loop = PeerLoop(a, b)
report = loop.step(candidates)
```

## 规则

- 共识：`|a-b| <= tolerance`，作为互学样本；
- 分歧：进 `disagreements`，不强制拉平；
- 塌缩：相关性过高或分歧率过低，报警；
- 两个 Agent 独立权重，共享同一套特征/词表接口；
- 生成器是可选依赖：没有训练好的 B 时，先用手工候选/扰动候选。

## 还没有

- 真正把 critic 接回生成器做联合训练；
- 共识样本的实际优化；
- 分歧样本的人耳裁决；
- 完整的 anti-collapse 正则。
