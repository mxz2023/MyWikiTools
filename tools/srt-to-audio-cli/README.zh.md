# srt-to-audio

[English](README.md)

属于 [MyWikiTools](../../README.zh.md)（`tools/srt-to-audio-cli/`）。

把一份 SRT 读成一条音频。`video-to-srt`（`vts`）负责写出字幕，`srt-to-video`（`stv`）负责放回视频。这个工具把字幕读出来。

| 入口 | 命令 |
|------|------|
| 短命令 | **`sta`** |
| 长命令 | **`srt-to-audio`** |

需要 macOS 和系统的 `afconvert`。默认用神经网络声音晓晓（`zh-CN-XiaoxiaoNeural`），要联网，不需要 API key。问句音高略高，感叹句稍亮，省略号放轻。仍想用系统朗读时加 `--engine say`。

```bash
pipx install ./tools/srt-to-audio-cli
sta 字幕/讲座.srt
sta 字幕/讲座.srt -o 字幕/讲座.m4a --engine say --voice Tingting
```

已安装旧版时，在仓库根目录执行 `pipx install --force ./tools/srt-to-audio-cli`。

省略 `-o` 时，文件写到 `~/MyResource/音频/<原名>.aiff`（和 `vts` 一样，可用环境变量 `VIDEO_TO_SRT_LIBRARY` 改资料库根目录）。目录不存在时会创建。输出已存在时不覆盖，除非加上 `--force`。

每一条字幕说成 22050 Hz、16 位、单声道 WAV，再按字幕顺序接成一条。默认引擎是 `edge`。`--engine say` 时仍用 `say -o`。上一句已经读完时，用静音把下一句对齐到它的开始时间。某一句读得太长时，后面的字幕往后顺延，不加速、不裁短。最后一句如果提前读完，会补静音到该句的结束时间。

```bash
sta 字幕/讲座.srt --dry-run
sta 字幕/讲座.srt -o 字幕/讲座.wav --json-output
```
