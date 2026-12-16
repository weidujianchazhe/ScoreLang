# 生成与渲染链路

## 已有

```text
token 序列
  → tokenizer.to_score()
  → ScoreV02
  → s02_to_ms.from_s02()
  → MSDocument
  → ms_md.dumps()
  → MS .md
  → ms_md.compile_song()
  → Song.save_delivery()
  → .md / .pdf / .mid / .wav
```

入口：

```python
from agent.render import write_delivery
write_delivery(tokens, "inbox/demo", "demo", render=True)
```

- `render=False` 只写 MS `.md`；
- `render=True` 调现有交付链。

## 当前限制

- 没有训练好的 B，`MusicAgent.write()` 还没有可用生成器；
- `LMGenerator.from_checkpoint()` 已可接 checkpoint；
- `Song.save_delivery` 的音频音色取决于本机声库；
- 当前工程没有内置高质量钢琴声库。

## 声库/渲染器建议

| 用途 | 推荐 |
|---|---|
| 钢琴独奏 | **Salamander Grand Piano V3**（SFZ，CC-BY 3.0） |
| SFZ 渲染器 | **sfizz** |
| SF2 兜底 | **FluidSynth** |
| 快速试听 | 现有 MIDI + 系统音源 |

选择理由：

- Salamander 是完整采样钢琴，动态层次和踏板细节比 GM 钢琴好；
- sfizz 对 SFZ 支持稳定，适合离线渲染；
- FluidSynth 只作为没有 SFZ 时的兜底，不作为主音色。

不要把声库放进仓库；用 `renderers.local.json` 指向本机路径。
