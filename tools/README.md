# tools/ · 生产脚本（工程外）

> **这里不是引擎。** 引擎只出 `.mid`；把 MIDI 变成能听的 WAV 在工程外做。
> 边界依据：`score-model/docs/spec/PLAYBACK.md`、`KNOWN_LIMITS.md`。

## 有什么

| 脚本 | 输入 | 输出 | 说明 |
|---|---|---|---|
| `midi_to_wav.py` | `.mid` 或目录 | `*_concert.wav` | FluidSynth 离线渲染 + 温暖 EQ + 轻饱和 + 真峰值归一化；**只出 WAV** |
| `ds_render.py` | 曲谱 `.md`（含「## 人声段」歌词） | 人声 `*.wav` | DiffSinger（OpenUtau 口径）中文歌声渲染；见下方「人声渲染」 |

## 用法

```powershell
# 单文件
python midi_to_wav.py piece.mid -o out\piece_concert.wav --eq-warm --saturate

# 多文件（多乐器分轨）：目录里所有 .mid 各自渲染后混音
python midi_to_wav.py out\midi\ -o out\album_concert.wav --eq-warm --saturate
```

## 外部依赖（不在本仓库）

| 组件 | 位置 | 状态 |
|---|---|---|
| FluidSynth 2.6.1 | `F:\output\tools\fluidsynth\...\bin\fluidsynth.exe` | ✅ |
| sfizz 1.2.3 | `F:\output\tools\sfizz\bin\Release\sfizz_render.exe` | ✅（等 SFZ 音色） |
| MuseScore_General.sf3 | `F:\output\tools\soundfonts\MuseScore_General.sf3` | ✅ 可用 |
| **Arachno SoundFont 1.0**（148 MB） | `F:\output\tools\soundfonts\arachno\` | ✅ **GM 首选**（免费使用；再分发/商用查官网许可） |
| FluidR3 GM2-2.SF2 | `F:\output\tools\soundfonts\fluid\FluidR3 GM2-2.SF2` | ✅ 可用 |
| Salamander Grand Piano | `F:\output\tools\soundfonts\salamander\` | ✅（**仅钢琴**，SFZ 不读 Program Change） |

音色优先级：
- **多音色**：Arachno → MuseScore_General → FluidR3（`--engine auto` 会先扫 MIDI 里的 Program 判断是否多音色）
- **纯钢琴**：Salamander + sfizz

## 人声渲染（ds_render.py）

DiffSinger 声库「绮萱」+ nsf_hifigan 声码器，把曲谱里带歌词的主唱轨渲染成干声。
**本脚本是 OpenUtau DiffSinger 渲染链的 Python 复刻**，不是自创配方——
算法出处写在 `ds_render.py` 顶部注释里，改代码前先读那三条「最容易写错的事」。

```powershell
# 曲谱的「## 人声段」里带歌词
python ds_render.py song.md -o out\song_vocal.wav

# 歌词另给：一行一个音节，空行 = 休止
python ds_render.py song.md -o out\song_vocal.wav --lyrics lyrics.txt

# 指定主唱乐器轨（曲谱里有多条人声时）
python ds_render.py song.md -o out\vocal.wav --inst 1 --debug
```

外部依赖（不在本仓库）：

| 组件 | 位置 | 状态 |
|---|---|---|
| OpenUtau（便携版） | `F:\output\tools\vocal\OpenUtau\` | ✅ 已装（**声库未导入**，本脚本不依赖它） |
| DiffSinger 中文声库「绮萱」v2.7.0 | `F:\output\tools\vocal\voicebanks\Qixuan\` | ✅ |
| nsf_hifigan 声码器 | `F:\output\tools\vocal\deps\nsf_hifigan\nsf_hifigan.onnx` | ✅ |

路径可用环境变量 `SCORE_VOICEBANK` / `SCORE_VOCODER` 或 `--voicebank` / `--vocoder` 覆盖。

### 声库里的四套模型，各管一段

| 模型 | 管什么 | 关键参数 |
|---|---|---|
| `dsconfig.yaml` → acoustic | 声学模型（mel） | `f0`(Hz)、`durations`(逐音素帧数)、`velocity`(=1.0 速度倍率)、`depth`(≤0.6)、`steps`(20) |
| `dsdur/` | **只管时长** | `predict_dur=true`，输出逐音素绝对帧数 |
| `dsvariance/` | **只管气声/浊音** | `predict_dur=false`，输出不做 sigmoid，夹 [-96,0]；`retake` 必须全 True |
| `dspitch/` | 音高模型 | 本脚本的渲染链**不用**（音高直接来自曲谱） |

### 单位约定（实测校准，改代码前先看 `ds_render.py` 顶部注释）

- pitch / variance 的 `pitch` 输入输出 = **MIDI 半音**（69 = A4 = 440 Hz），超出目标音 ±12 半音被截断。
- acoustic / 声码器的 `f0` = **Hz**。
- acoustic 的 `velocity` = `2^((VELC-100)/100)`，**默认 1.0**（速度倍率，不是音符力度）。
- variance 输出**不做 sigmoid**，直接夹到 [-96, 0]；`retake` 全 True。
- 帧长 = hop 512 @ 44.1 kHz = **11.6099 ms**；head/tail 各补 8 帧 SP，音素之间的空隙也补 SP。
- **SP 段的 `f0` 必须为 0**：DiffSinger 训练数据里静音就是静音，喂持续音高会让模型在 SP 段也唱出来，
  形成一层和人声一样响的嗡声（实测分离度从 ~0 dB 变成 46 dB）。

### 三条最容易写错的（写错就退化成「人声听不出来 + 一堆噪音」）

1. **声母归属上一个音符**。官方 `ProcessWord/ProcessPart` 把一个音节里第一个元音之前的部分
   （声母）挂到**前一个音符**的时段末尾，韵母才占满自己那个音符。写成「声母在音符开头」，
   韵母会迟到一大截，起音听起来是空的。
2. **时长由 dsdur 模型给**，再按比例拉伸到音符栅格上；头组（SP + 句首声母）保持预测的绝对时长。
3. **单位别搞混**（见上表）。旧版把 Hz 喂进 pitch、把 MIDI 数当 Hz 送声码器，
   激励源变成 69 Hz 蜂鸣——那就是「一堆噪音」的来源。

### 验收：Whisper 转写 + f0 自相关

- **可懂度门禁** = Whisper 转写人声（`faster-whisper` 1.2.1 + large-v3，
  模型在 `F:\AppDataMoved\VoiceStudioData\models\models--Systran--faster-whisper-large-v3\`）。
  旧渲染转出来是「由 Amara.org 社群提供的字幕」这种纯幻觉；修好后整句能逐字对上。
- ⚠ **Whisper 对孤立短音节误判率高**：判质量必须用整句（≥10 音节），
  且裁掉前后静音再测（大片静音会诱发 Whisper 的字幕幻觉）。
- ⚠ **Whisper 模型吃内存**，识别必须**另起进程**跑，和 ONNX 同进程会被 OOM 杀掉。
- **f0 轨迹**用自相关核对是否贴合目标音高（渲染侧指标，不受 ASR 抖动影响）。
- 成品混音后要再看一次**噪声底**：人声轨在乐句间隙的 RMS 应为 0（见 `mix_final.py` 的静默检查）。

### 混音要点（`inbox/*/_work/mix_final.py`）

- 电平要在**「有人声的那几秒」上比**，不能拿两轨各自整段 RMS 比——
  人声整段 RMS 会被乐句间的静音拉低，直接比会让人声缩成一团躲在伴奏后面。
- DiffSinger 输出的**波峰因数约 20 dB**，光靠线性增益提不上去：一提峰值就削。
  要用压缩器 + 峰值限幅器压动态，再提 RMS。
- 混响的脉冲响应**必须低通**：直接用白噪声当 IR，尾巴是嘶嘶的高频噪声，叠在人声上就是「一堆噪音」。
- 双二阶滤波若用直接 I 递推，**必须先按 a₀ 归一化**，否则极点跑到单位圆外，8.5M 样本跑完溢出成 NaN。
  本工程改用频域精确滤波（`biquad_fft`）。
- 频域滤波里 `z = exp(-jω)` 的 **ω 必须是弧度/采样点**，不是弧度/秒。

## 规则

1. **只交 WAV**：flac 可归档，mp3 不做（项目裁定）。
2. 渲染参数变更要写交接记录（音量/混响/EQ 都会改变听感）。
3. 这里不放引擎能力：需要模型语义（音域/鼓组/踏板）的改动，回 `score-model/`。
