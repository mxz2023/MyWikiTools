"""Bilingual CLI help strings (EN / 中文). See repo docs/cli-help-standard.md."""

ROOT_HELP = """
Read text aloud on macOS. / 在 Mac 上把文字读出来。

Command: tts

Workflow / 流程:
  1. tts "今天天气不错"                 # speak one sentence / 读一句
  2. tts -f article.txt                  # speak a file / 读文件
  3. echo 一段话 | tts                   # speak stdin / 读管道
  4. tts voices                          # list installed voices / 列出本机声音

Defaults / 默认:
  macOS say. Prefers a Chinese voice (Tingting, then Meijia, then any zh_*).
  使用系统 say。优先中文声音（婷婷、美佳，再任意 zh_*）。
  --rate omitted uses the system rate. / 不写 --rate 时用系统语速。

Exit codes / 退出码:
  0 ok; 2 bad input (empty text or more than one source); 3 say missing or not macOS

Agent output: put --json-output before the text. Speak returns voice, characters, and rate.
voices returns the installed voice list.
""".strip()

EPILOG = (
    "Only macOS is supported in this version. / 这一版只支持 macOS。"
)

OPT_LANG = "Help text language: both | en | zh / help 文案语言."
OPT_JSON_OUTPUT = "Print a JSON result on stdout / 在标准输出打印 JSON 结果"
OPT_FILE = "Read text from this UTF-8 file / 从该 UTF-8 文件读取文字"
OPT_VOICE = "say voice name (default: Chinese if installed) / say 声音名（默认有中文就用中文）"
OPT_RATE = "Words per minute for say -r / say 语速，每分钟字数"
OPT_TEXT = "Text to read. Omit to use --file or stdin / 要读的文字。省略则用 --file 或管道"

CMD_VOICES = "List voices installed for say / 列出 say 可用声音"
