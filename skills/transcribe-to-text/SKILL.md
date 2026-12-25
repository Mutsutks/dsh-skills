---
name: transcribe-to-text
description: 把 B站视频/音频（BV号、链接）或本地音视频转成文本稿：下载→本地 SenseVoice 识别→按句切分→生成 md/txt→更新索引。只返回简短摘要，转写正文和原始 JSON 不进对话，省 token。
whenToUse: 用户要求“转录成文字/语音稿/逐字稿/字幕”“把这个视频或音频转文字”“整理某 BV 的语音稿”，或要查看、查找已转写稿的片段时使用。
metadata:
  version: 1.0.0
  language: zh-CN
---

# transcribe-to-text

本地 SenseVoice 转写，不调用 LLM；转写正文只落盘，不读进对话。

## 安装

首次使用前按 [references/setup.md](references/setup.md) 安装 `ffmpeg`、Python 依赖，并把 SenseVoice 模型放到本 skill 的 `models/`（或设置环境变量）。模型和本地虚拟环境不入库。

## 命令

下文用 `& $T <参数>`，其中 `$T` 指向本 skill 的 `scripts/transcribe.cmd`（Windows）；其他系统运行 `python scripts/transcribe.py`。

```powershell
$T = "$env:USERPROFILE\.dsh\skills\transcribe-to-text\scripts\transcribe.cmd"
& $T "BVxxxxxxxxxx"          # B站 BV 号 / URL
& $T "C:\path\video.mp4"     # 本地视频/音频
```

默认输出 `./transcripts/<ID>/`；已存在会自动跳过（`--force` 重转）。可选参数：`--out-root`、`--id`、`--title`、`--lang zh|auto|en|ja|ko|yue`（默认 `zh`）、`--threads`。

查看已转写稿的片段（必须带范围或关键词）：

```powershell
& $T show BVxxxxxxxxxx --from 00:33 --to 01:10
& $T show BVxxxxxxxxxx --grep 关键词 --max-chars 1500
```

其他命令：`& $T list`、`& $T index`（重建索引）。

## 省 token 规则

1. 只把命令返回的 3–5 行摘要拿进上下文，**不要读整篇 md/txt/jsonl**；用户没要全文时不要输出全文。
2. 用户问“讲了什么/某段说了什么”时，先用 `show` 取相关片段（默认最多 2500 字符），不要 `read` 整个文件。
3. 转写完成后，用 1–2 句话报告标题、时长、文件路径；需要交付就用文件卡片。
4. 纯转写不要用 `video_understand`（它会调用 LLM 摘要并烧 token）；它只适合画面/视觉问题。

## 输出结构

`transcripts/<ID>/`：`<ID>_语音稿.md`（带时间戳）、`<ID>_语音稿.txt`（纯文本）、`transcript.jsonl`、`meta.json`；
`transcripts/INDEX.md` 与 `index.json` 为总索引。

## 注意

- 自动转写会有同音字；只有要引用关键句时才回视频/字幕核对（截帧看字幕），不要为了“校对”把整篇稿子读进对话。
- 依赖：`sherpa_onnx`、SenseVoice 模型（`models/model.int8.onnx` + `models/tokens.txt`，或 `TRANSCRIBE_MODEL`/`TRANSCRIBE_TOKENS`）、`ffmpeg`/`ffprobe`；B站下载用 `yt-dlp`（会优先在 DSH 插件目录里查找）。
- 支持本地视频/音频，以及 `yt-dlp` 能解析的 URL。
