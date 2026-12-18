# video-extract-audio

[English](README.md)

属于 [MyWikiTools](../../README.zh.md)（`tools/video-extract-audio-cli/`）。

从视频里抽出音频，存成 wav 或 mp3。画面会被丢掉。

| 入口 | 命令 |
|------|------|
| 短命令 | **`vea`** |
| 长命令 | **`video-extract-audio`** |

需要 Python 3.11+，并且 `PATH` 里有 `ffmpeg`。mp3 使用 LAME（`libmp3lame`）。Homebrew 的 `ffmpeg` 已包含它。

```bash
pipx install ./tools/video-extract-audio-cli
vea clip.mp4
vea clip.mp4 -o clip.mp3
```

已安装旧版时，在仓库根目录执行 `pipx install --force ./tools/video-extract-audio-cli`。

## 输出

wav 是 16 位 PCM（`pcm_s16le`）。mp3 默认 192 kbps，可用 `--bitrate 128k` 修改（32k–320k）。

默认做成 wav。输出文件名以 `.mp3` 结尾，或写了 `--format mp3`，则做成 mp3。`--format` 必须和扩展名一致。

省略 `-o` 和位置参数 `OUTPUT` 时，文件写在视频旁边，名为 `<原名>.wav`（格式是 mp3 时为 `<原名>.mp3`）。输出已存在时不覆盖，除非加上 `--force`。

`--track 0` 选择音频轨。`0` 是第一条。

```bash
vea clip.mp4
vea clip.mp4 talk.wav
vea clip.mp4 -o talk.mp3 --bitrate 320k
vea "my clip.mp4" -o "my clip.wav" --dry-run
```

`--dry-run` 只打印 ffmpeg 命令，不检查视频里是否真有音频。`--json-output` 在标准输出打印一个 JSON（`status`、`format`、路径、编码、码率、音轨、`ffmpeg` 参数）。本工具发现的参数或文件问题退出码是 2；加上 `--json-errors` 时，标准错误是 `{"status":"error","error":"..."}`。ffmpeg 执行失败退出码是 1。视频里没有音频时退出码是 2。

帮助语言：`--lang both|en|zh`，或环境变量 `VEA_CLI_LANG`。

Agent skill：[`skills/video-extract-audio-cli/SKILL.md`](../../skills/video-extract-audio-cli/SKILL.md)。
