---
name: xunji-cli
description: >-
  Reads the user's own 训记 training logs and body metrics only through the
  xunji or xj command. Use when the user asks to view 训记, 训练记录, 体重,
  体脂, 围度, or 身体数据. Mentioning 训记 alone is not a request to fetch data.
---

# 训记命令（第一期只查看）

## 这是什么

用 `xunji` 或短命令 `xj` 查看用户自己的训记训练和身体数据。第一期只有读取，以及查看本机最近一次成功结果。命令参数在 [reference.md](reference.md)。

## 硬性规则

1. 只有用户明确要看自己的训练或身体数据时才运行命令。只是提到「训记」两个字，不拉数据。
2. 只运行 `xunji` / `xj`。不要用 curl，不要自己拼网址，不要另写脚本发请求，也不要自己存一套训练或身体数据来代替命令。
3. 不要修改、创建或删除训记里的数据，也不要提供 dry_run 或 --confirm。用户要求改数据、记饮食、看官方计划或改 Agent 模版时，直接说第一期只能查看，不要发请求。
4. 不要把密钥写进对话、命令回显或文件。密钥失效时，请用户回训记 App 重新申请，再用 `xunji config set` 更新。
5. 不要把佳明、苹果健康、小米的数据说成训记的数据。
6. 不要做医疗诊断。身体数字原样转述。
7. 限频时把等待时间告诉用户。不要自己循环打命令，也不要用 `show` 冒充刚刚同步成功。

## 安装

在 MyWikiTools 仓库根目录：

```bash
pipx install ./tools/xunji-cli
xunji setup
xunji config set train --api-key "<训练密钥>"
xunji config set body --api-key "<身体密钥>"
```

## 凭证

只有训练和身体两类。优先级：`--api-key` > `XUNJI_TRAIN_API_KEY` 或 `XUNJI_BODY_API_KEY` > `~/.config/xunji/config.toml`。`--api-key` 只覆盖这一次命令所属的那一类。

## 输入输出

查看数据时加上 `--json-output --json-errors`。成功时标准输出只有一个 JSON，里面有 `status`、`headers`、`body`、`saved_to`。`show` 的 `status` 为 `null`，并带有 `saved_at` 和 `request`。

| 退出码 | 含义 |
|--------|------|
| 0 | 成功 |
| 1 | 网络失败、响应无法解析，或还没有本机结果（`no_local_sync`） |
| 2 | 参数不合法 |
| 3 | 没有这类密钥（`missing_api_key`） |
| 4 | 对方拒绝、业务未成功，或本地限频（`too_frequent`） |
| 5 | 对方服务器错误 |

对方若返回 `apikey missing`、`apikey invalid` 或 `仅VIP可用`，把意思告诉用户，不要贴出旧密钥。限频错误里的 `retry_after_ms` 是还要等待的毫秒数。

## 意图到命令

| 用户要看 | 命令 |
|----------|------|
| 某一天的训练 | `xunji train read --date YYYY-MM-DD --json-output --json-errors` |
| 要在终端直接看每组重量、次数、完成情况 | `xunji train read --date YYYY-MM-DD --full`，不要加 `--json-output` |
| 心率、未打勾组、RPE、备注、休息秒数 | 同一条训练读取加上 `--full` |
| 一段日期的体重、体脂、围度 | `xunji body query --start YYYY-MM-DD --end YYYY-MM-DD --json-output --json-errors` |
| 只要其中几项 | 重复 `--type`。腰围用 `weist` |
| 上次拉到的结果，或明确说先别联网 | `xunji train show` 或 `xunji body show`，同样加 JSON 参数 |

用返回的 JSON 用普通话回答。说「我用训记命令查看了你某天的训练」或「查看了这段日期的身体记录」。不要说调用了开放接口。不要贴完整 JSON，除非用户要看原始数据。

没有心率摘要时，说这次没有可导出的心率。缺少原始心率数组不是失败。

日期超出服务端窗口时，原样转述对方的拒绝。不要在本地另外卡死日期。
