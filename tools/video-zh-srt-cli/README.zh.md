# video-zh-srt

输入英语视频，输出同目录下的简体中文字幕 `.zh.srt`。工具只生成字幕文件，不修改视频。

## 安装

需要 Python 3.10+、`ffmpeg` 和可访问的 OpenAI 兼容 Chat Completions API。

```bash
brew install ffmpeg
pipx install ./tools/video-zh-srt-cli
```

首次运行会下载 faster-whisper 模型。设置翻译服务：

```bash
export SUBTITLE_API_KEY='你的密钥'
export SUBTITLE_API_MODEL='服务提供的模型名'
# 非 OpenAI 服务另设：export SUBTITLE_API_URL='https://服务地址/v1/chat/completions'
```

运行：

```bash
video-zh-srt '/Users/gemini/Downloads/偷情1.mp4'
```

默认输出 `/Users/gemini/Downloads/偷情1.zh.srt`。可用 `-o` 指定输出，`--force` 覆盖已有文件，`--whisper-model` 调整识别模型（默认 `medium`），`--device cpu` 强制 CPU。

Codex 或 Cursor 可以在终端运行该命令并协助审校 SRT，但其订阅权限不会自动提供翻译 API 密钥。音频识别在本机运行；字幕文本会发送到配置的翻译 API，请按视频隐私要求选择服务。

时间码来自英文语音识别结果；翻译只替换文本。建议在播放器中重点抽查开头、中段、结尾的同步，以及人名、数字和专有名词。工具不会自动保证逐句准确。
