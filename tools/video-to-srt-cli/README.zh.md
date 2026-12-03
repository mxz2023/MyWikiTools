# video-to-srt

输入英语视频，输出同目录下的字幕 `.srt`，可选中文、英文或中英双语。工具只生成字幕文件，不修改视频。

## 安装

需要 Python 3.10+、`ffmpeg`。默认使用已登录的 Codex CLI 翻译，无需 API Key。

```bash
brew install ffmpeg
pipx install ./tools/video-to-srt-cli
```

首次运行会下载 faster-whisper 模型。先确认 Codex 登录：

如果曾安装旧版，请在仓库根目录运行 `pipx install --force ./tools/video-to-srt-cli` 更新依赖；新版已包含 SOCKS 代理所需的 `socksio`。

```bash
codex login status
```

运行：

```bash
video-to-srt '/Users/gemini/Downloads/偷情1.mp4'
```

通过 `--language` 选择输出语言；默认 `both`：

```bash
video-to-srt --language zh '/path/to/video.mp4'    # video.zh.srt
video-to-srt --language en '/path/to/video.mp4'    # video.en.srt
video-to-srt --language both '/path/to/video.mp4'  # video.bilingual.srt
```

英文模式不调用 Codex 或 Cursor 翻译。中文和双语模式会将识别出的英文字幕翻译为中文。

一次同时生成三种文件：

```bash
video-to-srt --all-languages '/path/to/video.mp4'
```

会输出 `video.zh.srt`、`video.en.srt` 和 `video.bilingual.srt`；只转写一次，中文翻译也只运行一轮。可与 `--force` 一起使用以覆盖已有文件。

也可选用已登录的 Cursor CLI：`video-to-srt --translator cursor 视频.mp4`。先运行 `agent status` 检查登录。只有选择 `--translator api` 时，才需要设置 `SUBTITLE_API_KEY` 和 `SUBTITLE_API_MODEL`；兼容服务还可设置 `SUBTITLE_API_URL`。

默认输出 `/Users/gemini/Downloads/偷情1.bilingual.srt`。可用 `-o` 指定输出，`--force` 覆盖已有文件，`--whisper-model` 调整识别模型（默认 `medium`），`--device cpu` 强制 CPU。

音频识别在本机运行；字幕文本会发送到所选 Codex、Cursor 或 API 服务，请按视频隐私要求选择。Codex 调用在临时目录以只读模式运行；Cursor 调用使用 Ask 模式。长视频会分批调用，可能消耗订阅额度。

转写按 60 秒窗口处理，前后各保留 5 秒上下文，并按词级时间戳切分。时间码来自英文语音识别结果；翻译只替换文本。建议在播放器中重点抽查开头、中段、结尾的同步，以及人名、数字和专有名词。工具不会自动保证逐句准确。
