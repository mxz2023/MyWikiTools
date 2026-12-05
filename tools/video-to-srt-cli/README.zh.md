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

命令也可简写为 `vts`，例如 `vts -a '/path/to/video.mp4'`。更新已安装版本后，`vts` 才会出现在命令行。

`vts -h` 按 `Usage:`、`Options:`、`Commands:` 展示帮助。`vts generate 视频.mp4` 与直接运行 `vts 视频.mp4` 等价；`vts describe` 输出命令的 JSON 契约。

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

## 按文件内容复用转写

程序按视频文件内容保存转写记录，不看旁边有没有检查点。内容用整文件 SHA-256 识别：复制、改名或换目录后，只要字节相同，并且 Whisper 模型、设备相同，就直接使用已有字幕，不再识别。每完成一个 60 秒转写窗口、每完成一个翻译批次都会写入记录。记录默认在 `~/.cache/video-to-srt/`；设置 `VIDEO_TO_SRT_CACHE` 可改位置。字幕成功写出后记录仍保留，供以后的相同文件使用。

```bash
video-to-srt --all-languages --codex-model gpt-6-luna '/path/to/video.mp4'
```

若要丢掉这份内容的转写记录并重新识别，添加 `--restart-transcription`。记录损坏或与当前内容、模型、设备对不上时，命令会报错并保留文件。旧版写在视频旁边的 `视频名.video-to-srt.json` 会在内容、模型和设备都一致时自动导入到上述缓存，然后删除旁边的文件。

也可选用已登录的 Cursor CLI：`video-to-srt --translator cursor 视频.mp4`。先运行 `agent status` 检查登录。只有选择 `--translator api` 时，才需要设置 `SUBTITLE_API_KEY` 和 `SUBTITLE_API_MODEL`；兼容服务还可设置 `SUBTITLE_API_URL`。

## Agent / Skill 集成

所有参数都可通过 `video-to-srt -h` 查看中英双语说明。常用短选项：`-l` 语言、`-a` 一次输出三种、`-m` Codex 模型、`-o` 输出路径、`-f` 覆盖、`-r` 重新转写、`-j` JSON 结果、`-e` JSON 错误、`-s` JSON 参数契约；其余短选项见帮助。

`--describe` 输出当前 CLI 的 JSON 契约，供 Agent 或 Skill 在运行时读取命令、参数、默认值、语言模式、文件后缀、输出通道和退出码：

```bash
video-to-srt --describe
# 等价：video-to-srt -s
```

调用时加 `--json-output`，标准输出只包含一个 JSON 结果对象；转写和翻译进度写到标准错误：

```bash
video-to-srt --language both --json-output '/path/to/video.mp4'
# 等价：video-to-srt -l both -j -e '/path/to/video.mp4'
```

成功结构：`{"status":"success","video":"...","outputs":["..."],"cue_count":42,"languages":["both"]}`。用 `--json-errors` 时，参数错误和处理错误会在标准错误输出 `{"status":"error","error":"..."}`；退出码 `0` 表示成功、`1` 表示处理失败、`2` 表示参数或配置错误。Agent 应同时检查退出码和 JSON `status`。

`--all-languages` 会自动生成三个不同文件，不能与 `--output` 同时使用。单语言模式可用 `-o` 指定一个输出文件。避免覆盖文件时不要传 `--force`；若确实要覆盖，先由用户确认目标文件。

默认输出 `/Users/gemini/Downloads/偷情1.bilingual.srt`。可用 `-o` 指定输出，`--force` 覆盖已有文件，`--whisper-model` 调整识别模型（默认 `medium`），`--device cpu` 强制 CPU。

音频识别在本机运行；字幕文本会发送到所选 Codex、Cursor 或 API 服务，请按视频隐私要求选择。Codex 调用在临时目录以只读模式运行；Cursor 调用使用 Ask 模式。长视频会分批调用，可能消耗订阅额度。

转写按 60 秒窗口处理，前后各保留 5 秒上下文，并按词级时间戳切分。时间码来自英文语音识别结果；翻译只替换文本。建议在播放器中重点抽查开头、中段、结尾的同步，以及人名、数字和专有名词。工具不会自动保证逐句准确。

每个 SRT 写出后会单独检查时间段。重叠字幕会合成一条；双语字幕合并后仍保持中文一行、英文一行。连续重叠过长时会在下一条开始处断开，避免一条字幕持续过久或文字过长。处理数量会输出到进度日志。
