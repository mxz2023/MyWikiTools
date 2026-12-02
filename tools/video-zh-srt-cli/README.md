# video-zh-srt

Generate a Simplified Chinese `.zh.srt` file from an English video. The video is not modified.

Requires Python 3.10+, `ffmpeg`, `faster-whisper` (installed with the package), and an OpenAI-compatible Chat Completions translation API.

```bash
pipx install ./tools/video-zh-srt-cli
export SUBTITLE_API_KEY='your-key'
export SUBTITLE_API_MODEL='your-model'
video-zh-srt '/path/to/video.mp4'
```

Set `SUBTITLE_API_URL` for a compatible non-OpenAI endpoint. The default output is `/path/to/video.zh.srt`; use `-o` to change it and `--force` to overwrite it. See [中文说明](README.zh.md).
