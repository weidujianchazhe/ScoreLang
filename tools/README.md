# tools/ · 生产脚本（工程外）

> **这里不是引擎。** 引擎只出 `.mid`；把 MIDI 变成能听的 WAV 在工程外做。
> 边界依据：`score-model/docs/spec/PLAYBACK.md`、`KNOWN_LIMITS.md`。

## 有什么

**推荐入口是 `render_plan.py`**：它读曲谱、出「要听见什么」的计划与作业单、
告诉你每轨该用哪个渲染器（或为什么没有）。下面其余脚本是它调用的执行件。

| 脚本 | 输入 | 输出 | 说明 |
|---|---|---|---|
| `render_plan.py` | 曲谱 `.md` | `.renderplan.json` / `.renderjob.json` / `.render-report.md` | **总入口**：出渲染计划 + 匹配渲染器 + 自检；有阻塞返回码 2 |
| `midi_to_wav.py` | `.mid` 或目录 | `*_concert.wav` | FluidSynth/sfizz 离线渲染 + 温暖 EQ + 轻饱和 + 真峰值归一化；**只出 WAV** |
| `ds_render.py` | 曲谱 `.md`（含「## 人声段」歌词） | 人声 `*.wav` | DiffSinger（OpenUtau 口径）中文歌声渲染；见下方「人声渲染」 |
| `vocal_guide_midi.py` | 曲谱 `.md` | 声乐引导 `.mid` | Format 1，歌词写 **FF05 Lyric** → 拖进 Synthesizer V / 人声编辑器 |
| `sing_render.py` | 曲谱 `.md`（+ ACV 采样库索引） | 人声 `wav` + `singplan.json` | **自研后端**：按段合成/拼接，唯一能兑现韵尾时间；`--backend acv` 换真人采样 |
| `song_mkv.py` | 伴奏 `wav` + 人声 `wav` + 曲谱 | `.mkv` + `.mix.wav` / `.srt` | 多音轨封装（混音/伴奏/人声 + 字幕），统一母带增益 |
| MP3 编码 | `*.wav` | `*.mp3` | `lameenc` 192 kbps CBR（≈5 MB / 3.5 分钟）；见下方「MP3 交付」 |

## 先出计划（render_plan.py）

```powershell
# 出计划 + 作业单 + 人可读报告
python tools\render_plan.py song.md --out inbox\song --explain

# 直通纯器乐：出计划并顺手导 MIDI
python tools\render_plan.py song.md --out inbox\song --emit-midi --bpm 88

# 看这台机器装了哪些渲染器
python tools\render_plan.py --list-renderers

# 严格模式：任何能力缺失都阻塞（默认 balanced：只阻塞结构性的）
python tools\render_plan.py song.md --out inbox\song --policy strict
```

计划里每个需求都带严重度：`structural`（兑现不了就不是这首曲子）/ `audible`
（踏板、力度弧、音头）/ `cosmetic`（明暗、激励、声调微差）。
`balanced` 只让 `structural` 阻塞，其余降级并留痕——这样换引擎不会悄悄改掉音乐。

## 多音轨封装（song_mkv.py）

```powershell
# 最简：两条 wav 直接封
python tools\song_mkv.py -i inbox\song\inst.wav -v inbox\song\vocal.wav -o inbox\song\song.mkv

# 带曲谱 → 自动生成 SRT 歌词 + 按谱面做 ducking
python tools\song_mkv.py -i inbox\song\inst.wav -v inbox\song\vocal.wav ^
    --score song.md -o inbox\song\song.mkv --lyrics-srt --duck 3 --lufs -14

# 人声有起播偏移（比如 ds_render 没加 --align-zero）就显式给
python tools\song_mkv.py -i inst.wav -v vocal.wav -o song.mkv --vocal-offset-ms -500
```

约定：**轨 1 混音 / 轨 2 伴奏 / 轨 3 人声**，三条音轨共用同一母带增益——
播放器切轨不该忽大忽小。人声电平按「有声帧 RMS」自动匹配（峰值限 0.85），
偏移优先级是**命令行 > `<vocal>.json` 清单 > 0**。

### 声乐引导 MIDI（vocal_guide_midi.py）

给 Synthesizer V 这类「导入 MIDI 唱」的编辑器用。**只认 FF05 Lyric**（FF01 Text 不显示歌词）：

```powershell
python tools\vocal_guide_midi.py song.md -o inbox\song\vocal_guide.mid --bpm 88
python tools\vocal_guide_midi.py song.md -o inbox\song\v.mid --with-accompaniment --lyrics lyrics.txt
```

- 拖腔写 `-`，英文多音节写 `+`；规则来自 Synthesizer V 的 MIDI 交换约定。
- **单轨不能有叠音**：重叠会自动截到下一音起点并告警。
- 只有「文本是前音节后缀」才判拖腔——旧数据里整首歌共用一个 binding，
  按 binding 一律写 `-` 会让整首歌词只剩第一个字（踩过）。

## MP3 交付（用户明确要「压缩版」时）

默认仍交 WAV（无损、可复现）。**用户明确要求发压缩音频时**再出 MP3：

```powershell
pip install lameenc
python -c "import numpy as np,soundfile as sf,lameenc;d,sr=sf.read('x.wav',dtype='float32',always_2d=True);\
p=(np.clip(d,-1,1)*32767).astype('<i2');e=lameenc.Encoder();e.set_bit_rate(192);e.set_in_sample_rate(sr);\
e.set_channels(2);e.set_quality(2);e.silence();o=bytearray();\
[o.extend(e.encode(p[i:i+1152*64].tobytes())) for i in range(0,len(p),1152*64)];\
o.extend(e.flush());open('x.mp3','wb').write(bytes(o))"
```

要点：
- **不要用 libsndfile 写 MP3**：本机 libsndfile 的 MP3 编码固定只有 **33 kbps**，高频被砍光。
- 交付前必查**真峰值**（不是 sample peak）。用 **FFT 4x 过采样**分块估计，
  整曲一次性 4x FFT 会爆内存（9.2M 样本 ×4）。
- 提亮/高通用**线性相位 FIR 频率采样法**设计，别直接频域相乘（会变成时变滤波），
  也不要用一阶 RC 级联冒充低通（我写错过一次：`(jω0/(ω+jω0))` 是**低通**不是高通）。

## 用法

> **产出写哪儿**：示例里是 `inbox\<曲名>\`。工程区（`ScoreLang/`）不放 `out/`，
> 散落的 `wav`/`mp3`/`flac` 会被 `score-model/check_structure.py` 判失败。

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
| FluidR3 GM2.SF2 | `F:\output\tools\soundfonts\fluid\FluidR3 GM2.SF2` | ⚠️ 文件在，但 FluidSynth 报 "not a SoundFont"（可能下载不全），暂不可用 |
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

## 自研人声后端（sing_render.py）

```
python tools\sing_render.py song.md -o inbox\song\vocal_sing.wav --dump-plan inbox\song\singplan.json
python tools\sing_render.py song.md -o v.wav --tone-semis 0     # 完全按谱面音高，不摆声调

# 换真人采样后端（需要先建 ACV-001 采样库索引）
python tools\sing_render.py song.md -o v.wav --backend acv --bank <acv_bank.json>
```

前端 `audio/sing_score.py` 把「MS 发音段」翻成逐音素时间表（段级起止、段级声调、
音素→共振峰），后端二选一：

- `audio/sing_formant.py`：谐波叠加，只要 numpy，音色明显是合成的；
- `audio/sing_acv.py` + `audio/acv_bank.py`：从 ACV-001（CC BY-SA 4.0，男声）
  53053 个真人音素单元里挑片段，TD-PSOLA 对时对音高后拼接，**音色是真人**。

两条后端都**段级时间逐值等于曲谱**，这是 DiffSinger / SynthV 做不到的（它们的音素表是整韵）。
`singplan.json` 是核对用的：里面每个段的 `start_us/end_us` 应该和曲谱里的段一模一样。

`--backend acv` 的三个要点：颗粒要重采样到「两个输出周期」（不重采样会掉一个八度）、
选单元先看**原生基频**再看时长、接缝用 sin²/cos² 交叉淡化。
建库一次约 30 秒：

```
python -c "import sys;sys.path.insert(0,'score-model/audio');from acv_bank import build_index;\
build_index(r'F:/output/tools/vocal/datasets/ACV-001/cn', r'.../acv_bank.json')"
```

### 音素口径对照（audio/acv_phonemes.py）

自研后端只证明「段级语义能兑现」，音色要真得靠真实采样。`acv_phonemes.py` 是给
**单元拼接后端**准备的映射层：把我们的 `initial/medial/nucleus/coda` 翻成 ACV-001
数据集的中文音素（`ch A ng` / `f a N` / `d V N`），按官方 `dict-cn-CLI.txt` 逐条对齐。

```python
import acv_phonemes as acv
acv.phones_for("iang", "ch")       # ("iA", "ng")
acv.phones_for("i", "zh")          # ("ih",)   zhi/chi/shi/ri 的 i 是 ih
acv.ms_to_acv(note.phones, initial="ch", final="iang")   # 带时间的 AcvUnit 列表
```

三条规则：声母一对一（零声母走 `y/w/rr`）、**介音+韵腹合并**（ACV 没有这个边界）、
**韵尾独立并钉在 coda 段的真实时间上**。保真度：声母 ✅ / 韵尾 ✅ / 介音-韵腹 ❌。
覆盖与边界由 `tests/acv_phonemes_test.py`（10 项）守着，改表必须同步改那份字典节选。

## 规则

1. **只交 WAV**：flac 可归档，mp3 不做（项目裁定）。
2. 渲染参数变更要写交接记录（音量/混响/EQ 都会改变听感）。
3. 这里不放引擎能力：需要模型语义（音域/鼓组/踏板）的改动，回 `score-model/`。
