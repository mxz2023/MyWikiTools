# video-zh-srt

Generate a Simplified Chinese `.zh.srt` file from an English video. The video is not modified.

Requires Python 3.10+, `ffmpeg`, `faster-whisper` (installed with the package), and a signed-in Codex CLI by default. No API key is needed.
The package includes `socksio` for environments that download models through a SOCKS proxy. Reinstall an older local copy with `pipx install --force ./tools/video-zh-srt-cli`.

```bash
pipx install ./tools/video-zh-srt-cli
video-zh-srt '/path/to/video.mp4'
```

Use `--translator cursor` with a signed-in Cursor CLI. The optional `--translator api` mode requires `SUBTITLE_API_KEY` and `SUBTITLE_API_MODEL`, and accepts `SUBTITLE_API_URL` for compatible endpoints. The default output is `/path/to/video.zh.srt`; use `-o` to change it and `--force` to overwrite it. See [中文说明](README.zh.md).
