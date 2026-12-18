# audio-cut

[English](README.md)

属于 [MyWikiTools](../../README.zh.md)（`tools/audio-cut-cli/`）。

从一段音频里截取新文件。给出起点和终点，或起点和时长。

| 入口 | 命令 |
|------|------|
| 短命令 | **`acut`** |
| 长命令 | **`audio-cut`** |

需要 Python 3.11+，并且 `PATH` 里有 `ffmpeg` 和 `ffprobe`。

```bash
pipx install ./tools/audio-cut-cli
acut 讲座.m4a --start 1:00 --end 2:30 -o 讲座.片段.m4a
acut 讲座.wav --start 12.5 --duration 8 -o 讲座.片段.wav
```

已安装旧版时，在仓库根目录执行 `pipx install --force ./tools/audio-cut-cli`。

时间可以写成秒（`90`、`90.5`）、`分:秒`（`1:30`）、`时:分:秒`（`1:02:03.5`），或 `1m30s`。逗号当作小数点，所以 `1:02:03,5` 也可以。

默认按指定时间重编码，切点更准。加上 `--copy` 会原样复制音频数据包，更快，但切点可能差一点点，而且输出扩展名必须和原文件一样。

省略 `-o` 和位置参数 `OUTPUT` 时，文件写到 `~/MyResource/音频/<原名>.cut<扩展名>`（和 `vts` 一样，可用环境变量 `VIDEO_TO_SRT_LIBRARY` 改资料库根目录）。目录不存在时会创建。输出已存在时不覆盖，除非加上 `--force`。

```bash
acut 讲座.m4a --start 0 --duration 30 --dry-run
acut 讲座.m4a --start 1:00 --end 1:20 -o 讲座.片段.m4a --json-output --json-errors
```

`--dry-run` 只打印 ffmpeg 命令，不读取时长。`--json-output` 在标准输出打印一个 JSON（`status`、路径、`start`、`end`、`duration`、`ffmpeg` 参数）。参数或文件问题退出码是 2；加上 `--json-errors` 时，标准错误是 `{"status":"error","error":"..."}`。ffmpeg 执行失败退出码是 1。

支持的输出扩展名：`.wav` `.aif` `.aiff` `.caf` `.flac` `.m4a` `.mp4` `.aac` `.mp3` `.ogg` `.opus`。

帮助语言：`--lang both|en|zh`，或环境变量 `ACUT_CLI_LANG`。

Agent skill：[`skills/audio-cut-cli/SKILL.md`](../../skills/audio-cut-cli/SKILL.md)。
