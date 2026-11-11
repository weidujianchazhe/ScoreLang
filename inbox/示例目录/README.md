# 示例目录 · 《未完成スコア》

一份完整产出长什么样，看这里。

| 文件 | 是什么 |
|---|---|
| `未完成スコア.md` | MS 乐谱模型（源码）。七件编制 + `## 人声段` 里存着 371 个字的歌词 |
| `未完成スコア.html` | 自包含交付页：五线谱、段落图、逐小节密度、歌词、写作决策 |

**没带 mid / mp3 / wav** —— 它们是从 `.md` 复现出来的产物，不进版本库：

```bash
# 出 MIDI
python score-model/tools/mscli.py export 未完成スコア.md --midi out.mid
# 出音频（需要 FluidSynth 或 sfizz + 采样库）
python tools/midi_to_wav.py out.mid -o out.wav --engine auto --eq-warm --saturate
```

完整版（含音频）在本机 `inbox/未完成スコア/`。
