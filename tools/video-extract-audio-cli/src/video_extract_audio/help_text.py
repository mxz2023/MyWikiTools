"""Bilingual CLI help strings (EN / 中文)."""

from video_extract_audio.i18n import T

ROOT_HELP = "\n".join(
    [
        T(
            "Extract the audio from a video into a wav or mp3 file.",
            "从视频里抽出音频，存成 wav 或 mp3。",
        ),
        T(
            "The picture is dropped. wav is 16-bit PCM. mp3 is encoded with LAME.",
            "画面会被丢掉。wav 是 16 位 PCM。mp3 用 LAME 编码。",
        ),
        "",
        T("Commands: video-extract-audio | vea.", "命令：video-extract-audio，短命令 vea。"),
        "",
        "\b",
        T("Workflow", "流程") + ":",
        "  1. vea clip.mp4",
        "  2. vea clip.mp4 -o clip.mp3",
        "  3. vea clip.mp4 clip.wav --dry-run",
        "",
        "\b",
        T("Defaults", "默认") + ":",
        "  "
        + T(
            "Format is wav unless the output name ends in .mp3, or you pass --format mp3.",
            "默认 wav。输出文件名以 .mp3 结尾，或写了 --format mp3，则做成 mp3。",
        ),
        "  "
        + T(
            "With no output path, the file is written next to the video as <stem>.wav or <stem>.mp3.",
            "不指定输出时，写在视频旁边，文件名为 <原名>.wav 或 <原名>.mp3。",
        ),
        "  "
        + T(
            "mp3 bitrate defaults to 192k. The first audio track is used. Existing files are kept unless --force.",
            "mp3 默认码率 192k。使用第一条音频。已有文件不覆盖，除非 --force。",
        ),
        "  --lang both|en|zh，" + T("env", "环境变量") + " VEA_CLI_LANG",
        "",
        T("Exit codes", "退出码")
        + ": 0 "
        + T("success or dry-run", "成功或只打印命令")
        + "; 1 "
        + T("ffmpeg failed", "ffmpeg 失败")
        + "; 2 "
        + T("usage, missing file, or no audio track", "参数、文件缺失，或视频里没有音频"),
        "",
        T(
            "Agent output: add --json-output. Failures: --json-errors.",
            "给助手的成功输出加 --json-output。失败可加 --json-errors。",
        ),
    ]
)

EPILOG = T(
    "ffmpeg must be on PATH. mp3 needs a build with libmp3lame (Homebrew's ffmpeg includes it).",
    "PATH 里要有 ffmpeg。做 mp3 时构建里要带 libmp3lame（Homebrew 的 ffmpeg 已包含）。",
)

ARG_VIDEO = T("Input video. ffmpeg decides whether it can be read.", "输入视频。能否读取由 ffmpeg 判断。")
ARG_OUTPUT = T(
    "Output wav or mp3. Omit to write <stem>.wav next to the video. Do not also pass a different -o.",
    "输出的 wav 或 mp3。省略时在视频旁边写 <原名>.wav。不要再传一个不同的 -o。",
)
OPT_OUTPUT = T(
    "Output audio file. Same role as the optional OUTPUT argument.",
    "输出音频。和可选位置参数 OUTPUT 作用相同。",
)
OPT_FORMAT = T(
    "wav or mp3. Default follows the output suffix, otherwise wav.",
    "wav 或 mp3。默认看输出扩展名，否则是 wav。",
)
OPT_BITRATE = T(
    "mp3 bitrate (default: 192k, range 32k–320k). Not used for wav.",
    "mp3 码率（默认 192k，范围 32k–320k）。wav 不用这个参数。",
)
OPT_TRACK = T(
    "Zero-based audio track index (default: 0, the first audio track).",
    "音频轨序号，从 0 开始（默认 0，即第一条音频）。",
)
OPT_FORCE = T("Overwrite the output file.", "覆盖已有输出文件。")
OPT_DRY_RUN = T(
    "Print the ffmpeg command and do not run it.",
    "只打印 ffmpeg 命令，不执行。",
)
OPT_FFMPEG = T("ffmpeg executable (default: ffmpeg on PATH).", "ffmpeg 可执行文件（默认 PATH 里的 ffmpeg）。")
OPT_JSON_OUTPUT = T(
    "Print one JSON object on stdout: status, format, paths, codec, and the ffmpeg argv.",
    "在标准输出打印一个 JSON：含 status、format、路径、编码和 ffmpeg 参数。",
)
OPT_JSON_ERRORS = T(
    'Write {"status":"error","error":"..."} to stderr.',
    "错误以 status 和 error 的 JSON 写到标准错误。",
)
OPT_LANG = T("Help language: both | en | zh.", "帮助语言：both、en 或 zh。")
