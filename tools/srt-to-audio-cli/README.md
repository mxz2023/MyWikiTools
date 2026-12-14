# srt-to-audio

[简体中文](README.zh.md)

Part of the [MyWikiTools](../../README.md) monorepo (`tools/srt-to-audio-cli/`).

Speak an SRT file into one audio file. `video-to-srt` (`vts`) writes the SRT. `srt-to-video` (`stv`) puts it back on a video. This tool reads the cues aloud.

| Entry | Command |
|-------|---------|
| Short | **`sta`** |
| Long | **`srt-to-audio`** |

Requires macOS and the system `say` command (the same speech engine as `tts`). No network and no API key. `.aiff` and `.m4a` also use `afconvert`. `.wav` does not.

```bash
pipx install ./tools/srt-to-audio-cli
sta 字幕/讲座.srt
sta 字幕/讲座.srt -o 字幕/讲座.m4a --voice Tingting
```

Reinstall an older copy with `pipx install --force ./tools/srt-to-audio-cli`.

If `-o` is omitted, the file is written to `~/MyResource/音频/<stem>.aiff` (or `$VIDEO_TO_SRT_LIBRARY/音频`, the same library root as `vts`). The folder is created when missing. An existing file is left in place unless `--force`.

Each cue is synthesized with `say -o` to a 22050 Hz 16-bit mono WAV, then joined in cue order. Silence is inserted so a cue starts at its SRT timestamp when the previous line has already finished. A line that runs long shifts the later cues; speech is not sped up or cut off. If the last line finishes early, silence is added up to that cue's end time.

```bash
sta 字幕/讲座.srt --dry-run
sta 字幕/讲座.srt -o 字幕/讲座.wav --json-output
```
