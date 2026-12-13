# xunji-cli

[English](README.md)

[MyWikiTools](../../README.zh.md) 里的工具，目录是 `tools/xunji-cli/`。

查看本人训记里某一天的训练，或一段日期里的身体数据。第一期不会改动训记里的内容。

| 入口 | 命令 |
|------|------|
| 短命令 | **`xj`** |
| 长命令 | **`xunji`** |

## 开始使用

```bash
pipx install ./tools/xunji-cli
xunji setup
xunji config set train --api-key "<训练密钥>"
xunji config set body --api-key "<身体密钥>"
xunji train read --date YYYY-MM-DD --json-output --json-errors
xunji body query --start YYYY-MM-DD --end YYYY-MM-DD --json-output --json-errors
```

密钥在 `~/.config/xunji/config.toml`，只有 `train_api_key` 和 `body_api_key`。文件只有本人可读写。一次命令的取值顺序：`--api-key`，然后 `XUNJI_TRAIN_API_KEY` 或 `XUNJI_BODY_API_KEY`，然后配置文件。

读取成功后覆盖 `~/.local/share/xunji/last-train.json` 或 `last-body.json`。`train show` 和 `body show` 只读这两个文件，不联网。限频记在同目录的 `ratelimit.json`：普通训练读取 15 秒，`--full` 30 秒，身体查询 15 秒且不按日期范围分开。被限频时不改最近一次结果。

帮助语言：`--lang both|en|zh` 或 `XUNJI_CLI_LANG`。退出码：0 成功，1 网络、响应无法解析或没有本机结果，2 参数错误，3 没有密钥，4 对方拒绝或本地限频，5 对方服务器错误。

助手说明：[`skills/xunji-cli/SKILL.md`](../../skills/xunji-cli/SKILL.md)。
