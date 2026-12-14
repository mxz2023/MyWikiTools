---
name: srt-to-audio-cli
description: >-
  Turn an SRT subtitle file into one spoken audio file with sta or srt-to-audio.
  Use when the user wants to hear subtitles, read an SRT aloud, or make an
  audio track from cues produced by vts. 把 SRT 字幕读成一条音频时使用。
---

# 把 SRT 读成音频

## 这是什么

`video-to-srt`（`vts`）生成字幕。`srt-to-video`（`stv`）把字幕放回视频。要听字幕、或把字幕做成一条音频时，用 `sta` 或 `srt-to-audio`。

朗读用 macOS 自带的 `say`，和 `tts` 是同一个引擎。不联网，也不需要 API key。

## 安装

在 MyWikiTools 仓库根目录：

```bash
pipx install ./tools/srt-to-audio-cli
```

需要 macOS 上的 `say`。默认输出 `.aiff`，也会用到系统的 `afconvert`。只要 `.wav` 时不需要 `afconvert`。

## 硬性规则

1. 用户要把字幕读成音频时才运行。只是提到字幕文件，不自动朗读。
2. 只运行 `sta` / `srt-to-audio`。不要自己循环调用 `say` 来代替。
3. 不覆盖用户已有的音频，除非用户明确要求覆盖；覆盖时加 `--force`。
4. 输出路径不要写成原来的 SRT 路径。
5. 给助手看结果时加 `--json-output --json-errors`。成功时标准输出只有一个 JSON。
6. 找不到 `say` 时，把命令打印的中文说明告诉用户。不要改用云端语音服务。

## 意图到命令

| 用户要 | 命令 |
|--------|------|
| 读成默认 aiff | `sta 字幕/讲座.srt`（写到 `~/MyResource/音频/<原名>.aiff`） |
| 指定 m4a 和声音 | `sta 字幕/讲座.srt -o 字幕/讲座.m4a --voice Tingting` |
| 先看计划，不朗读 | `sta 字幕/讲座.srt --dry-run` |
| 给助手的 JSON | `sta 字幕/讲座.srt -o 字幕/讲座.wav --json-output --json-errors` |

`vts` 生成的中文字幕通常在 `~/MyResource/字幕/`。先用用户给出的 SRT；没给路径时再按这个目录查找，不要猜别的目录。

## 时间轴

上一句已经读完时，静音会把下一句对齐到字幕的开始时间。某一句读得比间隔长时，后面的字幕往后顺延，不加速、不裁短。`shifted_cues` 大于 0 表示有字幕没能卡在原时间上。用普通话说明输出文件在哪，以及有没有顺延。不要贴完整 JSON，除非用户要看原始数据。
