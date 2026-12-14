# srt-to-video

[English](README.md)

属于 [MyWikiTools](../../README.zh.md)（`tools/srt-to-video-cli/`）。

把一份 SRT 合并进新视频。`video-to-srt`（`vts`）负责从视频写出字幕；这个工具做后面一步：把字幕烧进画面，或给原视频加上一条软字幕。

| 入口 | 命令 |
|------|------|
| 短命令 | **`stv`** |
| 长命令 | **`srt-to-video`** |

需要 Python 3.11+，并且 `PATH` 里有 `ffmpeg`。烧录使用 ffmpeg 的 `subtitles` 滤镜，构建时要带 libass。Homebrew 的 `ffmpeg` 配方没有这个滤镜，`ffmpeg-full` 才有。软字幕不需要 libass。

```bash
pipx install ./tools/srt-to-video-cli
stv video.mp4 video.srt -o video.burned.mp4
stv video.mp4 video.srt -o video.soft.mp4 --mode soft
```

已安装旧版时，在仓库根目录执行 `pipx install --force ./tools/srt-to-video-cli`。

## 两种合并

默认 `--mode burn`。视频用 libx264 重编码（CRF 20，preset `medium`，像素格式 `yuv420p`），音频直接复制。路径里的空格、冒号、引号、逗号、方括号会按 subtitles 滤镜的规则转义，并且不经过 shell，macOS 和 Windows 都这样传给 ffmpeg。

`--mode soft` 复制视频和音频，再追加一条字幕：

| 输出 | 字幕编码 |
|------|----------|
| `.mp4` `.m4v` `.mov` | `mov_text` |
| `.mkv` | `srt` |
| `.webm` | `webvtt` |

软字幕语言默认 `chi`，可用 `--subtitle-language eng` 修改。mp4 的文本字幕不会保留 SRT 里的复杂样式。

省略 `-o` 和位置参数 `OUTPUT` 时，文件写到 `~/MyResource/视频/<原名>.subtitled<扩展名>`（和 `vts` 一样，可用环境变量 `VIDEO_TO_SRT_LIBRARY` 改资料库根目录）。目录不存在时会创建。输出已存在时不覆盖，除非加上 `--force`。

```bash
vts --language zh video.mp4
stv video.mp4 ~/MyResource/字幕/video.medium.src-en.zh.srt -o video.zh.mp4
stv video.mp4 subs.srt video.soft.mkv --mode soft
stv video.mp4 "my subs.srt" -o out.mp4 --dry-run
```

`--dry-run` 只打印 ffmpeg 命令。`--json-output` 在标准输出打印一个 JSON（`status`、`mode`、路径、编码、`ffmpeg` 参数）。本工具发现的参数或文件问题退出码是 2；加上 `--json-errors` 时，标准错误是 `{"status":"error","error":"..."}`。ffmpeg 执行失败退出码是 1。

帮助语言：`--lang both|en|zh`，或环境变量 `STV_CLI_LANG`。

烧录字体在 macOS 上默认 PingFang SC，在 Windows 上默认 Microsoft YaHei。用 `--font` 更换；`--font ""` 则交给 libass 自己选。

烧录默认带安全边距（左右 `--margin` 56 像素，底部 `--margin-v` 48 像素），长句会在画面内换行，减少贴边或被裁切。边距会随视频分辨率同比例缩放；需要更宽留白可加大数值，例如 `stv … --margin 96 --margin-v 72`。

Agent skill：[`skills/srt-to-video-cli/SKILL.md`](../../skills/srt-to-video-cli/SKILL.md)。
