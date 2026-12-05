# video-to-srt

输入一个英语视频，或一个文件夹。工具只生成字幕，不修改视频。成品字幕默认写到 `~/MyResource`，按文件名收成一个目录；转写过程记录写到 `~/.cache/video-to-srt`。

## 安装

需要 Python 3.10+、`ffmpeg`。默认使用已登录的 Codex CLI 翻译，无需 API Key。

```bash
brew install ffmpeg
pipx install ./tools/video-to-srt-cli
```

faster-whisper 模型会下载并缓存到 `~/MyLLM/faster-whisper`。先确认 Codex 登录：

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

可以传一个视频，也可以传一个文件夹。文件夹会连同子文件夹一起找视频。认这些后缀，大小写无所谓：`.mp4` `.mkv` `.mov` `.m4v` `.avi` `.webm` `.ts` `.m2ts` `.wmv` `.flv` `.mpg` `.mpeg`。其它文件会跳过。只传一个文件时，不按后缀拒绝，交给 ffmpeg 判断能不能读。`.mkv` 没有单独的解码处理：本来就是 `ffmpeg -i` 直接读，这次只是让文件夹扫描把 `.mkv` 算进去。

```bash
video-to-srt '/path/to/videos'
```

通过 `--language` 选择输出语言；默认 `both`：

```bash
video-to-srt --language zh '/path/to/video.mp4'    # 库里的 zh.srt
video-to-srt --language en '/path/to/video.mp4'    # 库里的 en.srt
video-to-srt --language both '/path/to/video.mp4'  # 库里的 bilingual.srt
```

英文模式不调用 Codex 或 Cursor 翻译。中文和双语模式会将识别出的英文字幕翻译为中文。

一次同时生成三种文件：

```bash
video-to-srt --all-languages '/path/to/video.mp4'
```

会在该视频文件名的目录里写出 `zh.srt`、`en.srt` 和 `bilingual.srt`。只转写一次，中文翻译也只运行一轮。

## 成品字幕

默认目录是 `~/MyResource`。要用别的目录，设置环境变量 `VIDEO_TO_SRT_LIBRARY`。这里只放成品 `.srt`，不放过程记录。

同一个视频的多份字幕按文件名收在一起，识别模型再分一层，避免换模型时盖掉原来的结果：

```text
~/MyResource/偷情1/medium/zh.srt
~/MyResource/偷情1/medium/en.srt
~/MyResource/偷情1/medium/bilingual.srt
```

目录名不带扩展名。已经有同名目录时，后来的用 `偷情1-2`、`偷情1-3`，依次往后排。同一个视频再次运行仍用原来的目录。

这个文件名目录里，这次要的语言字幕都已经在：不再转写、不再翻译。复制出来的另一个文件名会各自再写一套字幕，但内容相同就不再识别。还缺某种语言时，用缓存里的英文台词补翻译。已经做完的结果，换 `--device` 再跑也会跳过。要重做，加 `--force`。

`-o` 只能用于一个视频、一种语言，会额外写出你指定的那一个文件。文件夹模式不能加 `-o`。文件夹里某一个失败，后面的还会继续。有失败时退出码是 `1`；全部成功或跳过则是 `0`。

## 转写过程

过程文件在 `~/.cache/video-to-srt/<文件哈希>/<识别模型>/`。设置 `VIDEO_TO_SRT_CACHE` 可改这个目录。`checkpoint.json` 记下做到一半的进度，字幕写完后删除。`cues.json` 留下识别和翻译结果，供相同内容下次直接使用。每完成一个 60 秒转写窗口、每完成一个翻译批次都会保存。检查点认的是文件哈希、大小、识别模型和设备。没做完时换了设备，仍然会报错。`--restart-transcription` 丢掉未完成的检查点。已经做完的字幕要重做，用 `--force`。按 Ctrl+C 会停在当前视频，不再往下处理，并提示可以下次接着做，不会打出一长串报错。退出码是 `130`。

```bash
video-to-srt --all-languages --codex-model gpt-6-luna '/path/to/video.mp4'
```

检查点损坏，或和当前文件内容、识别模型、设备对不上时，命令会报错并留下该文件。先备份，再删掉它，或加上 `--restart-transcription` 从头转写。`--force` 会重做并覆盖已完成的字幕，不能用来修复一份损坏的检查点。

也可选用已登录的 Cursor CLI：`video-to-srt --translator cursor 视频.mp4`。先运行 `agent status` 检查登录。只有选择 `--translator api` 时，才需要设置 `SUBTITLE_API_KEY` 和 `SUBTITLE_API_MODEL`；兼容服务还可设置 `SUBTITLE_API_URL`。

## Agent / Skill 集成

所有参数都可通过 `video-to-srt -h` 查看中英双语说明。常用短选项：`-l` 语言、`-a` 一次输出三种、`-m` Codex 模型、`-o` 输出路径、`-f` 覆盖、`-r` 重新转写、`-j` JSON 结果、`-e` JSON 错误、`-s` JSON 参数契约；其余短选项见帮助。

`--describe` 输出当前 CLI 的 JSON 契约，供 Agent 或 Skill 在运行时读取命令、参数、默认值、语言文件名、字幕库位置、输出通道和退出码：

```bash
video-to-srt --describe
# 等价：video-to-srt -s
```

调用时加 `--json-output`，标准输出只包含一个 JSON 结果对象；转写和翻译进度写到标准错误：

```bash
video-to-srt --language both --json-output '/path/to/video.mp4'
# 等价：video-to-srt -l both -j -e '/path/to/video.mp4'
```

单个文件成功时是 `{"status":"success","video":"...","outputs":["..."],"cue_count":42,"languages":["both"]}`。库里已经有结果时，`status` 为 `skipped`。文件夹会输出 `{"status":"success","results":[...]}`，里面每个文件是 `success`、`skipped` 或 `error`。只要有一个失败，总状态就是 `error`，退出码是 `1`。用 `--json-errors` 时，参数错误会在标准错误输出 `{"status":"error","error":"..."}`。退出码 `0` 表示成功或跳过、`1` 表示处理失败、`2` 表示参数或配置错误。Agent 应同时检查退出码和 JSON `status`。

`--all-languages` 会自动生成三个不同文件，不能与 `--output` 同时使用。单个视频、单种语言时可用 `-o` 指定一个输出文件。文件夹不能加 `-o`。已经入库的结果默认跳过；确实要重做再传 `--force`，并先确认可以覆盖。

默认识别模型是 `medium`，可用 `--whisper-model` 调整，`--device cpu` 强制 CPU。双语字幕文件名是 `bilingual.srt`。

音频识别在本机运行；字幕文本会发送到所选 Codex、Cursor 或 API 服务，请按视频隐私要求选择。Codex 调用在临时目录以只读模式运行；Cursor 调用使用 Ask 模式。长视频会分批调用，可能消耗订阅额度。

转写按 60 秒窗口处理，前后各保留 5 秒上下文，并按词级时间戳切分。时间码来自英文语音识别结果；翻译只替换文本。建议在播放器中重点抽查开头、中段、结尾的同步，以及人名、数字和专有名词。工具不会自动保证逐句准确。

每个 SRT 写出后会单独检查时间段。重叠字幕会合成一条；双语字幕合并后仍保持中文一行、英文一行。连续重叠过长时会在下一条开始处断开，避免一条字幕持续过久或文字过长。处理数量会输出到进度日志。
