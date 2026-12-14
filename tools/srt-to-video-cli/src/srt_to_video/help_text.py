"""Bilingual CLI help strings (EN / 中文)."""

from srt_to_video.i18n import T

ROOT_HELP = "\n".join(
    [
        T(
            "Merge an SRT subtitle file into a new video.",
            "把 SRT 字幕合并进一个新视频。",
        ),
        T(
            "Burn-in draws the subtitles into the picture. Soft mode copies the video and adds a subtitle track.",
            "烧录把字幕画进画面。软字幕复制原视频，并追加一条字幕轨。",
        ),
        "",
        T("Commands: srt-to-video | stv.", "命令：srt-to-video，短命令 stv。"),
        "",
        "\b",
        T("Workflow", "流程") + ":",
        "  1. vts video.mp4",
        "  2. stv video.mp4 video.srt -o video.burned.mp4",
        "  3. stv video.mp4 video.srt -o video.soft.mp4 --mode soft",
        "",
        "\b",
        T("Defaults", "默认") + ":",
        "  "
        + T(
            "mode=burn re-encodes video with libx264 (CRF 20, preset medium) and copies audio.",
            "mode=burn 用 libx264 重编码视频（CRF 20，preset medium），音频直接复制。",
        ),
        "  "
        + T(
            "mode=soft copies video and audio. mp4/mov/m4v use mov_text; mkv uses an srt stream; webm uses webvtt.",
            "mode=soft 复制视频和音频。mp4/mov/m4v 用 mov_text；mkv 用 srt 字幕流；webm 用 webvtt。",
        ),
        "  "
        + T(
            "Output defaults to ~/MyResource/视频/<stem>.subtitled<suffix> (or $VIDEO_TO_SRT_LIBRARY/视频). Existing files are kept unless --force.",
            "默认输出到 ~/MyResource/视频/<原名>.subtitled<扩展名>（若设置了 VIDEO_TO_SRT_LIBRARY，则写到该目录下的视频）。已有文件不覆盖，除非 --force。",
        ),
        "  --lang both|en|zh，" + T("env", "环境变量") + " STV_CLI_LANG",
        "",
        T("Exit codes", "退出码")
        + ": 0 "
        + T("success or dry-run", "成功或只打印命令")
        + "; 1 "
        + T("ffmpeg failed", "ffmpeg 失败")
        + "; 2 "
        + T("usage, missing file, or ffmpeg/libass missing", "参数、文件或 ffmpeg/libass 缺失"),
        "",
        T(
            "Agent output: add --json-output. Failures: --json-errors.",
            "给助手的成功输出加 --json-output。失败可加 --json-errors。",
        ),
    ]
)

EPILOG = T(
    "ffmpeg must be on PATH. Burn-in needs the subtitles filter from a libass build. Homebrew's ffmpeg formula omits it; ffmpeg-full includes it. Soft mode does not need libass.",
    "PATH 里要有 ffmpeg。烧录需要带 libass 的 subtitles 滤镜。Homebrew 的 ffmpeg 配方不含它，ffmpeg-full 才有。软字幕不需要 libass。",
)

ARG_VIDEO = T("Input video. ffmpeg decides whether it can be read.", "输入视频。能否读取由 ffmpeg 判断。")
ARG_SRT = T("SubRip subtitle file.", "SubRip 字幕文件。")
ARG_OUTPUT = T(
    "Output video. Omit to write ~/MyResource/视频/<stem>.subtitled<suffix>. Do not also pass a different -o.",
    "输出视频。省略时写到 ~/MyResource/视频/<原名>.subtitled<扩展名>。不要再传一个不同的 -o。",
)
OPT_OUTPUT = T(
    "Output video. Same role as the optional OUTPUT argument.",
    "输出视频。和可选位置参数 OUTPUT 作用相同。",
)
OPT_MODE = T(
    "burn draws subtitles into the picture (default). soft adds a subtitle track and copies video and audio.",
    "burn 把字幕画进画面（默认）。soft 追加字幕轨，并复制视频和音频。",
)
OPT_FORCE = T("Overwrite the output file.", "覆盖已有输出文件。")
OPT_DRY_RUN = T(
    "Print the ffmpeg command and do not run it.",
    "只打印 ffmpeg 命令，不执行。",
)
OPT_VIDEO_CODEC = T(
    "Burn-in video encoder (default: libx264). copy is rejected. Ignored by soft mode.",
    "烧录时的视频编码器（默认 libx264）。不能用 copy。软字幕模式忽略。",
)
OPT_AUDIO_CODEC = T(
    "Burn-in audio encoder (default: copy). Ignored by soft mode.",
    "烧录时的音频编码器（默认 copy）。软字幕模式忽略。",
)
OPT_CRF = T(
    "libx264/libx265 quality for burn-in (default: 20, range 0-51). Ignored by soft mode.",
    "烧录时 libx264/libx265 的质量（默认 20，范围 0–51）。软字幕模式忽略。",
)
OPT_PRESET = T(
    "libx264/libx265 preset for burn-in (default: medium). Ignored by soft mode.",
    "烧录时 libx264/libx265 的 preset（默认 medium）。软字幕模式忽略。",
)
OPT_FONT = T(
    "Burn-in font name. Default is PingFang SC on macOS and Microsoft YaHei on Windows. Pass an empty string to skip. Ignored by soft mode.",
    "烧录字体。macOS 默认 PingFang SC，Windows 默认 Microsoft YaHei。传空字符串则不指定。软字幕模式忽略。",
)
OPT_FONTS_DIR = T(
    "Directory of fonts for burn-in. Ignored by soft mode.",
    "烧录时的字体目录。软字幕模式忽略。",
)
OPT_MARGIN = T(
    "Burn-in left and right inset in video pixels (default: 40). Lines stay on one row until they would cross this inset. Ignored by soft mode.",
    "烧录时左右留白（视频像素，默认 40）。一行能放下就保持一行，只有会贴边时才换行。软字幕模式忽略。",
)
OPT_MARGIN_V = T(
    "Burn-in distance from the bottom edge in video pixels (default: 12). Smaller sits lower. Ignored by soft mode.",
    "烧录时字幕距画面底边的距离（视频像素，默认 12）。数值越小越靠下。软字幕模式忽略。",
)
OPT_FONT_SIZE = T(
    "Burn-in font size in video pixels (default: 16). Ignored by soft mode.",
    "烧录字号，按视频像素（默认 16）。软字幕模式忽略。",
)
OPT_SPLIT_CLAUSES = T(
    "Before burn-in, split each cue at Chinese punctuation and share the original timing. Helps when VTS merged several shots into one line.",
    "烧录前在中文标点处拆分字幕，并均分原时间段。适合 vts 把多句合成一条的情况。",
)
OPT_WRAP_CHARS = T(
    "Max characters per burned-in line. Default is (video width - left margin - right margin) / font size. Ignored by soft mode.",
    "烧录时每行最多多少字。默认按（视频宽度 − 左右边距）÷ 字号计算。软字幕模式忽略。",
)
OPT_SUBTITLE_CODEC = T(
    "Soft-mode subtitle codec. Default follows the output suffix: mov_text, srt, or webvtt.",
    "软字幕的字幕编码。默认按输出扩展名选择 mov_text、srt 或 webvtt。",
)
OPT_SUBTITLE_LANGUAGE = T(
    "Soft-mode subtitle language tag (default: chi).",
    "软字幕的语言标记（默认 chi）。",
)
OPT_FFMPEG = T("ffmpeg executable (default: ffmpeg on PATH).", "ffmpeg 可执行文件（默认 PATH 里的 ffmpeg）。")
OPT_JSON_OUTPUT = T(
    'Print one JSON object on stdout: status, mode, paths, codecs, and the ffmpeg argv.',
    "在标准输出打印一个 JSON：含 status、mode、路径、编码和 ffmpeg 参数。",
)
OPT_JSON_ERRORS = T(
    'Write {"status":"error","error":"..."} to stderr.',
    "错误以 status 和 error 的 JSON 写到标准错误。",
)
OPT_LANG = T("Help language: both | en | zh.", "帮助语言：both、en 或 zh。")
