# 训记命令参考（第一期）

只通过 `xunji` 或 `xj` 查看。不要自己发请求。第一期不能修改训记数据。

## 全局参数

放在命令前后都可以：

```text
xunji --lang both|en|zh --timeout 30 -q --json-output --json-errors <命令>
```

`--timeout` 默认 30 秒。帮助语言也可设 `XUNJI_CLI_LANG`。

## 配置

```bash
xunji setup
xunji config set train --api-key "<训练密钥>"
xunji config set body --api-key "<身体密钥>"
xunji config show
xunji config path
```

`setup`、`config show`、`config path` 不访问网络。`config show` 只显示是否已配置和指纹。

## 训练读取

`POST https://trains.xunjiapp.cn/api_trains_for_llm_v2`

```bash
xunji train read --date 2026-04-02 --json-output --json-errors
xunji train read --date 2026-04-02 --full --json-output --json-errors
xunji train show --json-output --json-errors
```

请求体始终包含 `schema_version`（`train_open_api_v2`）、`datestr`、`include_full_data`。不加 `--full` 时 `include_full_data` 为 false，终端只列出动作名，并提示如何看明细。加上 `--full` 后终端先打这一行摘要，再打每个动作的每组重量、次数和是否完成；备注、休息秒数、心率仅在接口返回时显示。`--json-output` 仍输出对方原始 JSON。同一天普通读取 15 秒一次，完整读取 30 秒一次，两个窗口分开。成功后写入 `~/.local/share/xunji/last-train.json`。`train show` 只在这份文件来自 `--full` 时打印明细，否则提示重新 `train read --full`。HTTP 成功且 JSON 可解析即成功，不要求 `success === true`。

## 身体读取

`POST https://api.xunjiapp.cn/open/body/query_gzip`

```bash
xunji body query --start 2026-01-01 --end 2026-06-28 --json-output --json-errors
xunji body query --start 2026-01-01 --end 2026-06-28 --type weight --type bodyfat --json-output --json-errors
xunji body show --json-output --json-errors
```

没传的 `types`、`include_latest`、`include_records`、`limit`、`offset` 不会放进请求。`--latest` / `--no-latest` 和 `--records` / `--no-records` 不能成对同时给。类型只能是 `weight`、`bodyfat`、`neck`、`chest`、`weist`、`shoulder`、`bot`、`arm_left`、`arm_right`、`forearm_left`、`forearm_right`、`leg_left`、`leg_right`、`cav_left`、`cav_right`。腰围是 `weist`。

必须 `success === true` 才写入 `~/.local/share/xunji/last-body.json`。同一查询 15 秒一次，不按日期范围拆开。

## 本机查看

`show` 不联网，也不占用限频窗口。没有对应文件时退出码 1，`error` 为 `no_local_sync`。
