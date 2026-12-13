# xunji-cli

[简体中文](README.zh.md)

Part of the [MyWikiTools](../../README.md) monorepo (`tools/xunji-cli/`).

Read-only CLI for the signed-in user's Xunji training day and body metrics. Phase 1 does not change data in Xunji.

| Entry | Command |
|-------|---------|
| Short | **`xj`** |
| Long | **`xunji`** |

## Quick start

```bash
pipx install ./tools/xunji-cli
xunji setup
xunji config set train --api-key "<training-key>"
xunji config set body --api-key "<body-key>"
xunji train read --date YYYY-MM-DD --json-output --json-errors
xunji body query --start YYYY-MM-DD --end YYYY-MM-DD --json-output --json-errors
```

Keys live in `~/.config/xunji/config.toml` (`train_api_key`, `body_api_key` only). File mode is owner read/write. Resolution for one command: `--api-key`, then `XUNJI_TRAIN_API_KEY` or `XUNJI_BODY_API_KEY`, then the file.

A successful read replaces `~/.local/share/xunji/last-train.json` or `last-body.json`. `train show` and `body show` print that file and do not open a connection. Rate limits use `ratelimit.json` in the same directory: 15 seconds for a normal training read, 30 seconds for `--full`, and 15 seconds for every body query. A limited call does not replace the last result.

Help language: `--lang both|en|zh` or `XUNJI_CLI_LANG`. Exit codes: 0 success, 1 network or bad response or no local result, 2 usage, 3 missing key, 4 rejected or local rate limit, 5 server error.

Agent skill: [`skills/xunji-cli/SKILL.md`](../../skills/xunji-cli/SKILL.md).
