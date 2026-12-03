# video-to-srt

Generate a Chinese, English, or bilingual `.srt` file from an English video. The video is not modified.

Requires Python 3.10+, `ffmpeg`, `faster-whisper` (installed with the package), and a signed-in Codex CLI by default. No API key is needed.
The package includes `socksio` for environments that download models through a SOCKS proxy. Reinstall an older local copy with `pipx install --force ./tools/video-to-srt-cli`.

```bash
pipx install ./tools/video-to-srt-cli
video-to-srt '/path/to/video.mp4'
```

Select output language with `--language` (`both` is the default):

```bash
video-to-srt --language zh video.mp4    # video.zh.srt
video-to-srt --language en video.mp4    # video.en.srt
video-to-srt --language both video.mp4  # video.bilingual.srt
```

English-only mode skips translation. Chinese and bilingual modes translate recognized English cues.

Generate all three files in one transcription and translation run:

```bash
video-to-srt --all-languages video.mp4
```

This writes `video.zh.srt`, `video.en.srt`, and `video.bilingual.srt`.

Use `--translator cursor` with a signed-in Cursor CLI. The optional `--translator api` mode requires `SUBTITLE_API_KEY` and `SUBTITLE_API_MODEL`, and accepts `SUBTITLE_API_URL` for compatible endpoints. The default output is `/path/to/video.bilingual.srt`; use `-o` to change it and `--force` to overwrite it. See [中文说明](README.zh.md).
