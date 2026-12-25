# 安装与依赖

## 1. 外部命令

- `ffmpeg`、`ffprobe`：需在 `PATH` 中（或设置 `TRANSCRIBE_FFMPEG`、`TRANSCRIBE_FFPROBE`）。
- `yt-dlp`：下载 B站/URL 音频时使用；脚本也会在 DSH 插件目录中自动查找，或设置 `TRANSCRIBE_YTDLP`。
- Windows 用 `scripts/transcribe.cmd`；其他系统直接 `python scripts/transcribe.py`。可用 `TRANSCRIBE_PYTHON` 指定 Python。

## 2. Python 依赖

```powershell
python -m pip install -r scripts/requirements.txt
```

脚本使用 `numpy`、`sherpa_onnx`、`yt-dlp`。

## 3. SenseVoice 模型

下载 `csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17` 的 `model.int8.onnx` 和 `tokens.txt`，放到本 skill 的 `models/` 目录：

```powershell
New-Item -ItemType Directory -Force models
Invoke-WebRequest -Uri "https://huggingface.co/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17/resolve/main/model.int8.onnx" -OutFile "models/model.int8.onnx"
Invoke-WebRequest -Uri "https://huggingface.co/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17/resolve/main/tokens.txt" -OutFile "models/tokens.txt"
```

模型约 230 MB，不随仓库提交。也可以设置 `TRANSCRIBE_MODEL` 和 `TRANSCRIBE_TOKENS` 指向任意位置。

## 4. 检查

```powershell
& "$env:USERPROFILE\.dsh\skills\transcribe-to-text\scripts\transcribe.cmd" list
```

若报缺少模型，先确认 `models/model.int8.onnx` 与 `models/tokens.txt` 存在；若报缺少 `sherpa_onnx`，确认已用运行脚本的同一个 Python 安装依赖。
