---
name: srt-to-video-cli
description: >-
  Merge an SRT subtitle file into a new video with stv or srt-to-video.
  Use when the user wants to burn subtitles into a video, embed an SRT as a
  soft subtitle track, or combine a video with the SRT produced by vts.
  把字幕烧进视频或嵌入软字幕时使用。
---

# 把 SRT 合并进视频

## 这是什么

`video-to-srt`（`vts`）只生成字幕，不改视频。把字幕和视频合成新文件时，用 `stv` 或 `srt-to-video`，不要自己拼 ffmpeg 命令。

## 安装

在 MyWikiTools 仓库根目录：

```bash
pipx install ./tools/srt-to-video-cli
```

需要 `PATH` 里有 ffmpeg。烧录还需要带 libass 的 `subtitles` 滤镜。Homebrew 的普通 `ffmpeg` 没有这个滤镜，`ffmpeg-full` 才有。软字幕不需要 libass。

## 硬性规则

1. 用户要合成视频和字幕时才运行。只是提到字幕文件，不自动烧录。
2. 只运行 `stv` / `srt-to-video`。不要另写 ffmpeg 命令来代替。
3. 默认是烧录（`--mode burn`），会重编码视频。用户要保留画质、只要播放器可选字幕时，用 `--mode soft`。
4. 不覆盖用户已有的成片，除非用户明确要求覆盖；覆盖时加 `--force`。
5. 输出路径不要写成原视频路径。
6. 给助手看结果时加 `--json-output --json-errors`。成功时标准输出只有一个 JSON。

## 意图到命令

| 用户要 | 命令 |
|--------|------|
| 字幕画进画面 | `stv VIDEO SRT -o OUTPUT.mp4` |
| 软字幕，mp4 | `stv VIDEO SRT -o OUTPUT.mp4 --mode soft` |
| 软字幕，mkv（srt 字幕流） | `stv VIDEO SRT -o OUTPUT.mkv --mode soft` |
| 先看会执行的 ffmpeg | `stv VIDEO SRT -o OUTPUT --dry-run` |

`vts` 生成的中文字幕通常在 `~/MyResource/字幕/`。先用用户给出的 SRT；没给路径时再按这个目录和视频文件名查找，不要猜别的目录。

烧录失败且错误里写了没有 `subtitles` 滤镜时，告诉用户当前 ffmpeg 缺 libass，并询问要不要改用 `--mode soft`。不要静默改模式。

用普通话说明结果：烧录还是软字幕、输出文件在哪。不要贴完整 JSON，除非用户要看原始数据。
