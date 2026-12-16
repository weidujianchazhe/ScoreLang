# 乐谱技能层（score）

> 这一层负责“把谱写出来、校验、渲染、导出、导入”。  
> 实际代码仍在本目录的既有模块中；这里只做层入口与导航。

## 包含

| 目录 | 内容 |
|---|---|
| `ms/` | MS 1.0：模型、写作、校验、`.md` 读写 |
| `perform/` | 乐器、奏法、装饰音、动作 |
| `render/` | 五线谱/简谱/事件谱渲染 |
| `audio/` | MIDI / WAV / 合成 |
| `importers/` | MusicXML / MIDI / ABC 导入 |
| `tools/` | CLI / 服务入口 |
| `scripts/` | 批量 / 校准 |
| `samples/` | 写作样例 |
| `../docs/` | 规范与参考 |
| `../analysis/` | **共享测量层**：写谱诊断时调用，不归 score 所有 |

## 交付

```
.md（MS 模型）+ .pdf + .mid + .wav
```

## 不包含

- 学习权重（在 `../model/`）
- 语言/人声扩展（在 `../extras/vocal_lang/`）
