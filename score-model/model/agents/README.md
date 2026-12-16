# agents · A/B 两个 Agent 实例

`agent/` 是代码/模型层；`agents/` 是两份具体实例。

```text
agents/
├─ A/
│  ├─ config.json
│  ├─ state.json
│  └─ weights/
│     ├─ perf_model.safetensors
│     ├─ perf_model.config.json
│     └─ README.md
└─ B/
   ├─ config.json
   ├─ state.json
   └─ weights/
      ├─ perf_model.safetensors
      ├─ perf_model.config.json
      └─ README.md
```

- A/B 独立目录、独立 seed、独立权重路径；
- `perf_model.safetensors` 是占位权重，`trained:false`；
- 训练后覆盖各自 weights；
- `agent/a.py`、`agent/b.py` 是两个显式构建入口。
