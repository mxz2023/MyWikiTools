---
name: video-extract-audio-cli
description: >-
  Extract audio from a video into a wav or mp3 file with vea or
  video-extract-audio. Use when the user wants the soundtrack of a video
  saved as wav or mp3. 从视频里抽出音频、存成 wav 或 mp3 时使用。
---

# 从视频抽出音频

## 这是什么

给一个视频，用 `vea` 或 `video-extract-audio` 把里面的声音存成 wav 或 mp3。不要自己拼 ffmpeg 命令。

## 安装

在 MyWikiTools 仓库根目录：

```bash
pipx install ./tools/video-extract-audio-cli
```

需要 `PATH` 里有 ffmpeg。做 mp3 还需要带 `libmp3lame` 的构建。Homebrew 的 `ffmpeg` 已包含。

## 硬性规则

1. 用户要把视频里的声音存成音频文件时才运行。只是提到视频，不自动提取。
2. 只运行 `vea` / `video-extract-audio`。不要另写 ffmpeg 命令来代替。
3. 用户没说格式时用 wav。用户要 mp3 时用 `--format mp3`，或把输出文件名写成 `.mp3`。
4. 不覆盖用户已有的音频，除非用户明确要求覆盖；覆盖时加 `--force`。
5. 输出路径不要写成原视频路径。
6. 给助手看结果时加 `--json-output --json-errors`。成功时标准输出只有一个 JSON。

## 意图到命令

| 用户要 | 命令 |
|--------|------|
| 抽出 wav，放在视频旁边 | `vea VIDEO` |
| 指定 wav 路径 | `vea VIDEO -o OUTPUT.wav` |
| 抽出 mp3 | `vea VIDEO -o OUTPUT.mp3` |
| 更高码率的 mp3 | `vea VIDEO -o OUTPUT.mp3 --bitrate 320k` |
| 用第二条音轨 | `vea VIDEO -o OUTPUT.wav --track 1` |
| 先看会执行的 ffmpeg | `vea VIDEO -o OUTPUT --dry-run` |

用普通话说明结果：格式是 wav 还是 mp3、文件在哪。不要贴完整 JSON，除非用户要看原始数据。
