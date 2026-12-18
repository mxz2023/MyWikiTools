"""Bilingual CLI help strings (EN / 中文)."""

from audio_cut.i18n import T

ROOT_HELP = "\n".join(
    [
        T(
            "Cut one span from an audio file into a new file.",
            "从音频里截取一段，写成新文件。",
        ),
        T(
            "Give a start and an end, or a start and a duration.",
            "指定起点和终点，或起点和时长。",
        ),
        "",
        T("Commands: audio-cut | acut.", "命令：audio-cut，短命令 acut。"),
        "",
        "\b",
        T("Workflow", "流程") + ":",
        "  1. acut talk.m4a --start 1:00 --end 2:30 -o talk.clip.m4a",
        "  2. acut talk.wav --start 12.5 --duration 8 -o talk.clip.wav",
        "  3. acut talk.m4a --start 0 --duration 30 --dry-run",
        "",
        "\b",
        T("Defaults", "默认") + ":",
        "  "
        + T(
            "Re-encodes so the cut follows the requested time. --copy keeps the original packets and may land a little early or late.",
            "默认重编码，切点按指定时间。--copy 原样复制数据包，切点可能略早或略晚。",
        ),
        "  "
        + T(
            "Output defaults to ~/MyResource/音频/<stem>.cut<suffix> (or $VIDEO_TO_SRT_LIBRARY/音频). Existing files are kept unless --force.",
            "默认输出到 ~/MyResource/音频/<原名>.cut<扩展名>（若设置了 VIDEO_TO_SRT_LIBRARY，则写到该目录下的音频）。已有文件不覆盖，除非 --force。",
        ),
        "  "
        + T(
            "Times: 90, 90.5, 1:30, 1:02:03.5, 1m30s. A comma is a decimal point.",
            "时间可用 90、90.5、1:30、1:02:03.5、1m30s。逗号当作小数点。",
        ),
        "  --lang both|en|zh，" + T("env", "环境变量") + " ACUT_CLI_LANG",
        "",
        T("Exit codes", "退出码")
        + ": 0 "
        + T("success or dry-run", "成功或只打印命令")
        + "; 1 "
        + T("ffmpeg failed", "ffmpeg 失败")
        + "; 2 "
        + T("usage, missing file, bad time, or ffmpeg missing", "参数、文件、时间或 ffmpeg 缺失"),
        "",
        T(
            "Agent output: add --json-output. Failures: --json-errors.",
            "给助手的成功输出加 --json-output。失败可加 --json-errors。",
        ),
    ]
)

EPILOG = T(
    "ffmpeg and ffprobe must be on PATH. --dry-run does not read the duration.",
    "PATH 里要有 ffmpeg 和 ffprobe。--dry-run 不读取时长。",
)

ARG_INPUT = T("Input audio. ffmpeg decides whether it can be read.", "输入音频。能否读取由 ffmpeg 判断。")
ARG_OUTPUT = T(
    "Output audio. Omit to write ~/MyResource/音频/<stem>.cut<suffix>. Do not also pass a different -o.",
    "输出音频。省略时写到 ~/MyResource/音频/<原名>.cut<扩展名>。不要再传一个不同的 -o。",
)
OPT_OUTPUT = T(
    "Output audio. Same role as the optional OUTPUT argument.",
    "输出音频。和可选位置参数 OUTPUT 作用相同。",
)
OPT_START = T(
    "Start time. Examples: 0, 12.5, 1:30, 1:02:03, 1m30s.",
    "起点。例如 0、12.5、1:30、1:02:03、1m30s。",
)
OPT_END = T(
    "End time, same forms as --start. Do not combine with --duration.",
    "终点，写法和 --start 相同。不要和 --duration 一起用。",
)
OPT_DURATION = T(
    "Length of the clip, same forms as --start. Do not combine with --end.",
    "截取时长，写法和 --start 相同。不要和 --end 一起用。",
)
OPT_COPY = T(
    "Copy audio packets instead of re-encoding. Faster; the cut may miss the exact sample.",
    "直接复制音频数据包，不重编码。更快，切点可能对不齐采样。",
)
OPT_FORCE = T("Overwrite the output file.", "覆盖已有输出文件。")
OPT_DRY_RUN = T("Print the ffmpeg command and do not run it.", "只打印 ffmpeg 命令，不执行。")
OPT_FFMPEG = T("ffmpeg executable (default: ffmpeg on PATH).", "ffmpeg 可执行文件（默认 PATH 里的 ffmpeg）。")
OPT_JSON_OUTPUT = T(
    'Print one JSON object on stdout: status, paths, start, end, duration, and the ffmpeg argv.',
    "在标准输出打印一个 JSON：含 status、路径、起点、终点、时长和 ffmpeg 参数。",
)
OPT_JSON_ERRORS = T(
    'Write {"status":"error","error":"..."} to stderr.',
    "错误以 status 和 error 的 JSON 写到标准错误。",
)
OPT_LANG = T("Help language: both | en | zh.", "帮助语言：both、en 或 zh。")
