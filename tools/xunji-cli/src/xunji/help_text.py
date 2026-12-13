"""Bilingual CLI help strings (EN / 中文)."""

from xunji.i18n import T

ROOT_HELP = "\n".join(
    [
        T("Xunji training and body CLI.", "训记训练与身体数据命令行。"),
        T(
            "Phase 1 only views data. It does not change anything in Xunji.",
            "第一期只查看数据，不会改动训记里的内容。",
        ),
        "",
        T("Commands: xunji | xj.", "命令：xunji，短命令 xj。"),
        "",
        T("Workflow", "流程") + ":",
        "  1. xunji setup",
        "  2. xunji config set train --api-key <key>",
        "  3. xunji config set body --api-key <key>",
        "  4. xunji train read --date YYYY-MM-DD",
        "  5. xunji body query --start YYYY-MM-DD --end YYYY-MM-DD",
        "  6. xunji train show    |    xunji body show",
        "",
        T("Defaults", "默认") + ":",
        "  " + T("Config", "配置") + " ~/.config/xunji/config.toml",
        "  "
        + T("Latest successful result", "最近一次成功结果")
        + " ~/.local/share/xunji/",
        "  " + T("Timeout", "超时") + " 30s",
        "  --lang both|en|zh，" + T("env", "环境变量") + " XUNJI_CLI_LANG",
        "",
        T("Exit codes", "退出码")
        + ": 0 "
        + T("ok", "成功")
        + "; 1 "
        + T("network, bad response, or no local result", "网络、响应无法解析或没有本机结果")
        + "; 2 "
        + T("usage", "参数错误")
        + "; 3 "
        + T("missing key", "没有密钥")
        + "; 4 "
        + T("rejected or local rate limit", "对方拒绝或本地限频")
        + "; 5 "
        + T("server error", "对方服务器错误"),
        "",
        T(
            "Agent output: add --json-output. Failures: --json-errors.",
            "给助手的成功输出加 --json-output。失败可加 --json-errors。",
        ),
    ]
)

EPILOG = T(
    "After install, run `xunji setup` for where to request keys.",
    "安装后执行 `xunji setup`，查看去哪里申请密钥。",
)

OPT_LANG = T("Help language: both | en | zh", "帮助语言：both、en 或 zh")
OPT_TIMEOUT = T("HTTP timeout seconds", "HTTP 超时秒数")
OPT_QUIET = T("Less stderr", "减少 stderr")
OPT_JSON_OUTPUT = T(
    'Emit one {"status","headers","body","saved_to"} JSON object',
    "输出一个含 status、headers、body、saved_to 的 JSON",
)
OPT_JSON_ERRORS = T(
    'Write {"error","text"} JSON to stderr',
    "错误以含 error、text 的 JSON 写到 stderr",
)
OPT_API_KEY = T(
    "Key for this command only. Overrides env and config.",
    "只覆盖这一次命令所属的那一类密钥。",
)
OPT_DATE = T("Training day YYYY-MM-DD", "训练日期 YYYY-MM-DD")
OPT_FULL = T(
    "Fetch full training detail and print each set. Default request sends include_full_data false.",
    "拉取完整训练，并在终端打印每组明细。不加本选项时，请求里的 include_full_data 为 false。",
)
OPT_START = T("Range start YYYY-MM-DD", "开始日期 YYYY-MM-DD")
OPT_END = T("Range end YYYY-MM-DD", "结束日期 YYYY-MM-DD")
OPT_TYPE = T(
    "Body metric. Repeat to send several. Omit to leave types out of the request.",
    "身体指标，可重复。不传则请求里不带 types。",
)
OPT_LATEST = T(
    "Send include_latest true. Omit the flag to leave it out.",
    "请求里带 include_latest true。不传则不放这个字段。",
)
OPT_NO_LATEST = T("Send include_latest false.", "请求里带 include_latest false。")
OPT_RECORDS = T(
    "Send include_records true. Omit the flag to leave it out.",
    "请求里带 include_records true。不传则不放这个字段。",
)
OPT_NO_RECORDS = T("Send include_records false.", "请求里带 include_records false。")
OPT_LIMIT = T("Send limit when given.", "传入后才把 limit 放进请求。")
OPT_OFFSET = T("Send offset when given.", "传入后才把 offset 放进请求。")

CMD_SETUP = T(
    "How to request a training key and a body key. No network.",
    "说明去 App 申请训练密钥和身体密钥。不访问网络。",
)
CMD_CONFIG = T("Local keys for training and body.", "本机的训练密钥和身体密钥。")
CMD_CONFIG_SET = T(
    "Save one key. Domain is train or body.",
    "保存一类密钥。领域只能是 train 或 body。",
)
CMD_CONFIG_SHOW = T(
    "Show whether each key is set. Does not print the key.",
    "查看两类密钥是否已配置。不打印完整密钥。",
)
CMD_CONFIG_PATH = T("Print the config file path.", "打印配置文件路径。")
CMD_TRAIN = T("Read or show training.", "拉取或查看训练。")
CMD_TRAIN_READ = T(
    "Fetch one day and store the latest success locally.",
    "按日期拉取训练，并把这次成功结果存到本机。",
)
CMD_TRAIN_SHOW = T(
    "Show the last saved training result. No network.",
    "只看本机最近一次成功拉到的训练。不访问网络。",
)
CMD_BODY = T("Read or show body metrics.", "拉取或查看身体数据。")
CMD_BODY_QUERY = T(
    "Fetch a date range and store the latest success locally.",
    "按日期范围拉取身体数据，并把这次成功结果存到本机。",
)
CMD_BODY_SHOW = T(
    "Show the last saved body result. No network.",
    "只看本机最近一次成功拉到的身体数据。不访问网络。",
)
