"""Bilingual CLI help strings (EN / 中文)."""

from srt_to_audio.i18n import T

ROOT_HELP = "\n".join(
    [
        T(
            "Speak an SRT subtitle file into one audio file.",
            "把一份 SRT 字幕读成一条音频。",
        ),
        T(
            "Uses macOS say, the same speech engine as tts. No network and no API key.",
            "使用 macOS 的 say，和 tts 是同一个朗读引擎。不联网，也不需要 API key。",
        ),
        "",
        T("Commands: srt-to-audio | sta.", "命令：srt-to-audio，短命令 sta。"),
        "",
        "\b",
        T("Workflow", "流程") + ":",
        "  1. vts video.mp4",
        "  2. sta video.srt",
        "  3. sta video.srt -o video.m4a --voice Tingting",
        "",
        "\b",
        T("Defaults", "默认") + ":",
        "  "
        + T(
            "Output is ~/MyResource/音频/<stem>.aiff (or $VIDEO_TO_SRT_LIBRARY/音频). .wav is written directly; .aiff and .m4a go through afconvert.",
            "默认输出到 ~/MyResource/音频/<原名>.aiff（若设置了 VIDEO_TO_SRT_LIBRARY，则写到该目录下的音频）。.wav 直接写出；.aiff 和 .m4a 经 afconvert 转换。",
        ),
        "  "
        + T(
            "Voice prefers Tingting, then Meijia, then Sinji, then any zh_*. Omit --rate to use the system rate.",
            "声音优先婷婷、美佳、Sinji，再任意 zh_*。不写 --rate 时用系统语速。",
        ),
        "  "
        + T(
            "Each cue is spoken in order. Silence is inserted so a cue starts at its SRT time when the previous line has finished. A long line shifts the later cues; speech is not sped up or cut. The file is padded with silence to the last cue's end when speech finishes early.",
            "按字幕顺序朗读。上一句已经读完时，用静音把下一句对齐到它的开始时间。一句读得太长时，后面的字幕往后顺延，不加速、不裁短。最后一句提前读完时，补静音到该句结束时间。",
        ),
        "  "
        + T(
            "Existing files are kept unless --force.",
            "已有文件不覆盖，除非 --force。",
        ),
        "  --lang both|en|zh，" + T("env", "环境变量") + " STA_CLI_LANG",
        "",
        T("Exit codes", "退出码")
        + ": 0 "
        + T("success or dry-run", "成功或只打印计划")
        + "; 1 "
        + T("say or afconvert failed", "say 或 afconvert 失败")
        + "; 2 "
        + T("usage, missing file, or empty subtitles", "参数、文件或没有可朗读的字幕")
        + "; 3 "
        + T("say missing or not macOS", "没有 say，或不是 macOS"),
        "",
        T(
            "Agent output: add --json-output. Failures: --json-errors.",
            "给助手的成功输出加 --json-output。失败可加 --json-errors。",
        ),
    ]
)

EPILOG = T(
    "Requires macOS say. .aiff and .m4a also require afconvert, which ships with macOS. .wav does not.",
    "需要 macOS 的 say。.aiff 和 .m4a 还需要系统自带的 afconvert。.wav 不需要。",
)

ARG_SRT = T("SubRip subtitle file, UTF-8.", "SubRip 字幕文件，UTF-8。")
OPT_OUTPUT = T(
    "Output audio. Omit to write ~/MyResource/音频/<stem>.aiff. Suffix: .aiff, .aif, .wav, or .m4a.",
    "输出音频。省略时写到 ~/MyResource/音频/<原名>.aiff。扩展名可以是 .aiff、.aif、.wav、.m4a。",
)
OPT_FORCE = T("Overwrite the output file.", "覆盖已有输出文件。")
OPT_DRY_RUN = T(
    "Print the output plan and one say command. Do not synthesize.",
    "只打印输出计划和一条 say 命令，不朗读。",
)
OPT_VOICE = T(
    "say voice name (default: Chinese if installed).",
    "say 声音名（默认有中文就用中文）。",
)
OPT_RATE = T("Words per minute for say -r.", "say 语速，每分钟字数。")
OPT_JSON_OUTPUT = T(
    "Print one JSON object on stdout: status, paths, voice, cue count, and timing.",
    "在标准输出打印一个 JSON：含 status、路径、声音、条数和对齐情况。",
)
OPT_JSON_ERRORS = T(
    'Write {"status":"error","error":"..."} to stderr.',
    "错误以 status 和 error 的 JSON 写到标准错误。",
)
OPT_LANG = T("Help language: both | en | zh.", "帮助语言：both、en 或 zh。")
