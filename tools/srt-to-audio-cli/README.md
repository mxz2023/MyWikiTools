# srt-to-audio

[简体中文](README.zh.md)

Part of the [MyWikiTools](../../README.md) monorepo (`tools/srt-to-audio-cli/`).

Speak an SRT file into one audio file. `video-to-srt` (`vts`) writes the SRT. `srt-to-video` (`stv`) puts it back on a video. This tool reads the cues aloud.

| Entry | Command |
|-------|---------|
| Short | **`sta`** |
| Long | **`srt-to-audio`** |

Requires macOS and `afconvert`. The default voice is the neural voice Xiaoxiao (`zh-CN-XiaoxiaoNeural`). It needs a network connection and no API key. A question sits a little higher, an exclamation a little brighter, and an ellipsis softer. `--engine say` keeps the system reading voice.

```bash
pipx install ./tools/srt-to-audio-cli
sta 字幕/讲座.srt
sta 字幕/讲座.srt -o 字幕/讲座.m4a --engine say --voice Tingting
```

Reinstall an older copy with `pipx install --force ./tools/srt-to-audio-cli`.

If `-o` is omitted, the file is written to `~/MyResource/音频/<stem>.aiff` (or `$VIDEO_TO_SRT_LIBRARY/音频`, the same library root as `vts`). The folder is created when missing. An existing file is left in place unless `--force`.

Each cue is synthesized to a 22050 Hz 16-bit mono WAV, then joined in cue order. The default engine is `edge`. `--engine say` still uses `say -o`. Silence is inserted so a cue starts at its SRT timestamp when the previous line has already finished. A line that runs long shifts the later cues; speech is not sped up or cut off. If the last line finishes early, silence is added up to that cue's end time.

```bash
sta 字幕/讲座.srt --dry-run
sta 字幕/讲座.srt -o 字幕/讲座.wav --json-output
```
