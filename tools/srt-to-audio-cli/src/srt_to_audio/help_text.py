"""Bilingual CLI help strings (EN / 中文)."""

from srt_to_audio.i18n import T

ROOT_HELP = "\n".join(
    [
        T(
            "Speak an SRT subtitle file into one audio file.",
            "把一份 SRT 字幕读成一条音频。",
        ),
        T(
            "Default voice is zh-CN-XiaoxiaoNeural. Pitch and rate follow the cue's ending punctuation. --engine say keeps macOS say.",
            "默认用神经网络声音 zh-CN-XiaoxiaoNeural，按句末标点调整音高和语速。--engine say 仍用 macOS 的 say。",
        ),
        "",
        T("Commands: srt-to-audio | sta.", "命令：srt-to-audio，短命令 sta。"),
        "",
        "\b",
        T("Workflow", "流程") + ":",
        "  1. vts video.mp4",
        "  2. sta video.srt",
        "  3. sta video.srt -o video.m4a --engine say --voice Tingting",
        "",
        "\b",
        T("Defaults", "默认") + ":",
        "  "
        + T(
            "Output is ~/MyResource/音频/<stem>.aiff (or $VIDEO_TO_SRT_LIBRARY/音频). The neural voice needs the network and afconvert. --engine say writes .wav directly; .aiff and .m4a still use afconvert.",
            "默认输出到 ~/MyResource/音频/<原名>.aiff（若设置了 VIDEO_TO_SRT_LIBRARY，则写到该目录下的音频）。神经网络声音需要联网，并用 afconvert 转成 WAV。--engine say 时 .wav 直接写出；.aiff 和 .m4a 仍经 afconvert。",
        ),
        "  "
        + T(
            "A question ends higher, an exclamation a little brighter, an ellipsis softer. Other lines use a slightly slower chat pace. --rate applies only to --engine say.",
            "问句音高略高，感叹句稍亮，省略号放轻，其余用稍慢的聊天语速。--rate 只对 --engine say 有效。",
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
        + T("speech or afconvert failed", "说话或 afconvert 失败")
        + "; 2 "
        + T("usage, missing file, or empty subtitles", "参数、文件或没有可朗读的字幕")
        + "; 3 "
        + T("not macOS, or say is missing when --engine say", "不是 macOS，或 --engine say 时没有 say"),
        "",
        T(
            "Agent output: add --json-output. Failures: --json-errors.",
            "给助手的成功输出加 --json-output。失败可加 --json-errors。",
        ),
    ]
)

EPILOG = T(
    "Requires macOS and afconvert. The default voice also needs a network connection and no API key. --engine say uses the system say command.",
    "需要 macOS 和 afconvert。默认声音还要联网，不需要 API key。--engine say 使用系统的 say。",
)

ARG_SRT = T("SubRip subtitle file, UTF-8.", "SubRip 字幕文件，UTF-8。")
OPT_OUTPUT = T(
    "Output audio. Omit to write ~/MyResource/音频/<stem>.aiff. Suffix: .aiff, .aif, .wav, or .m4a.",
    "输出音频。省略时写到 ~/MyResource/音频/<原名>.aiff。扩展名可以是 .aiff、.aif、.wav、.m4a。",
)
OPT_FORCE = T("Overwrite the output file.", "覆盖已有输出文件。")
OPT_DRY_RUN = T(
    "Print the output plan. Do not synthesize.",
    "只打印输出计划，不说话。",
)
OPT_ENGINE = T(
    "edge (default, neural) or say (macOS reading voice).",
    "edge（默认，神经网络）或 say（macOS 机械朗读）。",
)
OPT_VOICE = T(
    "edge voice such as zh-CN-XiaoxiaoNeural, or a say voice when --engine say.",
    "edge 声音名，例如 zh-CN-XiaoxiaoNeural。--engine say 时填 say 的声音名。",
)
OPT_RATE = T(
    "Words per minute for say -r. Rejected when the engine is edge.",
    "say 语速，每分钟字数。引擎是 edge 时不能写。",
)
OPT_JSON_OUTPUT = T(
    "Print one JSON object on stdout: status, paths, voice, cue count, and timing.",
    "在标准输出打印一个 JSON：含 status、路径、声音、条数和对齐情况。",
)
OPT_JSON_ERRORS = T(
    'Write {"status":"error","error":"..."} to stderr.',
    "错误以 status 和 error 的 JSON 写到标准错误。",
)
OPT_LANG = T("Help language: both | en | zh.", "帮助语言：both、en 或 zh。")
