---
name: audio-cut-cli
description: >-
  Cut a span from an audio file with acut or audio-cut. Use when the user
  wants to trim audio by a start and end, or a start and duration, and write
  a new audio file. 按起点和终点，或起点和时长，截取音频并生成新文件时使用。
---

# 截取音频

## 这是什么

`acut` / `audio-cut` 从一段已有音频里截出新文件。起点加终点，或起点加时长，二选一。

## 安装

在 MyWikiTools 仓库根目录：

```bash
pipx install ./tools/audio-cut-cli
```

需要 `PATH` 里有 `ffmpeg` 和 `ffprobe`。

## 硬性规则

1. 用户要截取音频时才运行。只是提到音频文件，不自动截取。
2. 只运行 `acut` / `audio-cut`。不要自己拼 ffmpeg 命令来代替。
3. 终点和时长只能给一个。起点必填。
4. 不覆盖用户已有的音频，除非用户明确要求覆盖；覆盖时加 `--force`。
5. 输出路径不要写成原来的音频路径。
6. 给助手看结果时加 `--json-output --json-errors`。成功时标准输出只有一个 JSON。
7. 用户没要求更快的近似切点时，不要加 `--copy`。失败时把命令打印的中文说明告诉用户。

## 意图到命令

| 用户要 | 命令 |
|--------|------|
| 从 1:00 截到 2:30 | `acut 讲座.m4a --start 1:00 --end 2:30 -o 讲座.片段.m4a` |
| 从 12.5 秒起截 8 秒 | `acut 讲座.wav --start 12.5 --duration 8 -o 讲座.片段.wav` |
| 先看命令，不截 | `acut 讲座.m4a --start 0 --duration 30 --dry-run` |
| 给助手的 JSON | `acut 讲座.m4a --start 1:00 --end 1:20 -o 讲座.片段.m4a --json-output --json-errors` |

省略 `-o` 时，文件写到 `~/MyResource/音频/<原名>.cut<扩展名>`。用普通话说明新文件在哪、从第几秒截到第几秒。不要贴完整 JSON，除非用户要看原始数据。
