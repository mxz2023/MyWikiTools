# 飞书工具 Web 后管（设计）

> 状态：设计稿（待产品/架构评审 → 开发）  
> 范围：`fnotify`（`tools/feishu-notify-cli`）本机 Bridge 的监控与控制  
> 读者：本人运维 + 后续实现 Agent

### UI 效果图（各子页面）

| 页面 | 效果图 |
|------|--------|
| **总览** Dashboard | ![总览](./fnotify-admin-page-dashboard.jpg) |
| **运行控制** Control | ![运行控制](./fnotify-admin-page-control.jpg) |
| **日志** Logs | ![日志](./fnotify-admin-page-logs.jpg) |
| **会话** Sessions | ![会话](./fnotify-admin-page-sessions.jpg) |
| **高级** Advanced | ![高级](./fnotify-admin-page-advanced.jpg) |

首版合成示意（与上列分项一致，可作封面）：![封面示意](./fnotify-admin-ui-mockup.jpg)

## 1. 背景与目标

当前飞书 Bridge 通过 **launchd** 常驻、`~/.config/fnotify/config.yaml` 手工改 **harness**（cursor / codex / shell / 自定义），日志用 `tail -f ~/.config/fnotify/logs/bridge-daemon.log`。缺少统一界面做：

| 能力 | 说明 |
|------|------|
| **控制** | 切换 Agent harness、触发 Bridge 重载、查看/重置会话绑定 |
| **监控** | Bridge 是否在跑、当前配置、最近派发成败、in-flight |
| **日志** | 按日期浏览、关键字筛选、可选实时尾部 |

**目标**：在本机提供 **仅监听 loopback** 的 Web 后管，不依赖飞书、不暴露公网。

**非目标（首版不做）**：

- 多人账号、RBAC、云端托管
- 在浏览器里改工作区代码或关 `read_only` 后执行任意 shell（仅改 `config.yaml` 白名单字段）
- 替代 `lark-cli` 发消息（后管只管 Bridge，不发业务卡片）

## 2. 现状约束（实现必须尊重）

| 项 | 路径 / 行为 |
|----|-------------|
| 配置 | `~/.config/fnotify/config.yaml`，`bridge.default_harness`、`bridge.read_only`、`bridge.harnesses.*` |
| Harness 解析 | `dispatch.default_harness`、`configured_harness_names()`；`read_only` 时禁止 shell / 自定义 harness |
| 进程 | `launchctl` label `com.fnotify.bridge`；`kickstart -k` 重载 |
| 日志 | 单文件 `~/.config/fnotify/logs/bridge-daemon.log`（行内**多数无日期**，依赖文件或后续结构化） |
| 状态 | `dispatched_messages.json`、`in_flight`；`codex_sessions.json` / `cursor_sessions.json` |
| 代码热更 | `bridge-watch` 监视 **源码** mtime，**不**监视 `config.yaml` |

→ **切 harness 必须写配置 + 主动 reload bridge**（后管 API 一步完成）。

## 3. 产品功能（PRD 摘要）

### 3.1 页面信息架构

```
后管 (/admin)
├── 总览 Dashboard
├── 运行控制 Control
├── 日志 Logs
├── 会话 Sessions
└── 高级 Advanced（可选首版折叠）
```

### 3.2 总览 Dashboard

- Bridge：**运行中 / 未安装 / 已退出**（读 `launchctl print gui/$UID/com.fnotify.bridge`）
- 当前：**default_harness**、**workspace**、**read_only**、**agent_timeout_sec**
- 快捷指标：今日派发次数（来自结构化日志或 runs）、**in_flight** 条数、最后一次 `派发异常` 摘要
- 操作入口：一键 **重载 Bridge**

### 3.3 运行控制 Control

| 控件 | 行为 |
|------|------|
| Harness 下拉 | `cursor` \| `codex` \| `shell`（`read_only` 时灰掉）\| 配置里已有 `bridge.harnesses.<name>` |
| 只读开关 | 写 `bridge.read_only`；开只读时若当前为 shell/custom → 阻止保存并提示 |
| 应用并重载 | 原子：校验 → 写 YAML → `launchctl kickstart -k` |
| Bridge 启停 | `kickstart` / `bootout`（需二次确认） |
| 工作区 | 只读展示；首版不在网页改（避免误操作） |

**Harness「其他」**：首版只列出 **config 已声明** 的自定义 harness；不在 UI 里新建 argv（Advanced 可链到文档）。`deepseek` 等将来进 `feishu_notify.harnesses` 后自动出现在 API `GET /harnesses`。

### 3.4 日志 Logs

**需求**：按日期筛选、关键字、级别（info/warn/error 粗分）、分页或虚拟滚动。

**现状问题**：文本 log 行前缀多为 `[bridge]` / `[event]`，无 ISO 时间。

**分阶段方案**：

| 阶段 | 能力 |
|------|------|
| **MVP** | 读 `bridge-daemon.log` 全文/尾；**日期** = 文件 `mtime` 所属日 + 可选「引入按日滚动」后的 `bridge-daemon.YYYY-MM-DD.log` |
| **MVP+** | Bridge 并行写 **`logs/bridge.ndjson`**（每行 `ts, level, component, msg`），UI **优先按 ndjson 的 `ts` 过滤**；文本 log 保留给人 `tail` |
| **增强** | `GET /logs/tail` SSE 推送；下载某日 gzip |

UI：

- 日期选择器（默认今天）
- 搜索框（消息 ID、`harness=`、`派发异常`）
- 表格：时间 | 级别 | 组件 | 摘要
- 「跟随最新」开关（SSE）

### 3.5 会话 Sessions

- 列表：`codex_sessions.json` / `cursor_sessions.json`（chat_id、thread/session_id、`inbound_read_only`、`updated_at`）
- 操作：`fnotify codex reset` 等价 API（按 chat_id 或全部）
- 说明文案：Codex 只读与续聊策略（链到 `OPERATIONS.zh.md`）

### 3.6 高级 Advanced（可 v1.1）

- 只读展示 `config.yaml` 敏感段（redact token）
- `codex.executable`、`cursor.model` 等 **单字段** 编辑（仍走校验 + reload）
- 快捷链：安装/重装 daemon 脚本说明

### 3.7 验收标准（Acceptance）

1. 本机打开 `http://127.0.0.1:<port>/admin`，无 token 时 401（若配置了 token）。
2. 在 UI 将 harness 从 codex 切到 cursor（或反向），保存后 **10s 内** 新飞书消息走新 harness（日志可见 `就绪 harness=`）。
3. 日志页选择日期能看到该日记录；关键字可搜到 `message_id=om_`。
4. `read_only: true` 时 UI **不能** 选 shell/自定义。
5. 所有写操作仅改 `~/.config/fnotify/`，不碰仓库业务代码。

## 4. 技术架构

### 4.1 总体

```text
浏览器 (本机)
    │ HTTP(S) loopback
    ▼
fnotify admin serve  ──►  FastAPI (或 Starlette) + 静态前端
    │ read/write
    ├── config.yaml
    ├── launchctl (subprocess)
    ├── logs/*.log | *.ndjson
    └── sessions *.json

com.fnotify.bridge (现有，不变)
    └── fnotify bridge --workspace …
```

- **独立进程** `fnotify admin serve`，与 bridge **解耦**（bridge 崩溃后管仍可看日志、重拉 bridge）。
- 可选 launchd：`com.fnotify.admin`（`RunAtLoad` + `KeepAlive`）。

### 4.2 目录（建议）

```text
tools/feishu-notify-cli/src/feishu_notify/admin/
  __init__.py
  app.py              # FastAPI factory
  auth.py             # Bearer token
  bridge_control.py   # launchctl, status
  config_api.py       # load/save 白名单字段
  harness_api.py      # 列表 + 校验
  logs_api.py         # ndjson + 文本回退
  sessions_api.py
  static/dist/        # Vite 构建产物（源码在 admin-ui/）
```

CLI 入口：`fnotify admin serve --host 127.0.0.1 --port 8787`

依赖：`fastapi` + `uvicorn` 写入 `pyproject.toml` optional extra `[admin]`。

### 4.3 HTTP API（v1）

| Method | Path | 说明 |
|--------|------|------|
| GET | `/api/v1/health` | 后管自身 ok |
| GET | `/api/v1/bridge/status` | launchctl state, harness, workspace, pid 等 |
| POST | `/api/v1/bridge/reload` | kickstart -k |
| POST | `/api/v1/bridge/stop` | bootout（需 `confirm=true`） |
| POST | `/api/v1/bridge/start` | bootstrap 或 kickstart |
| GET | `/api/v1/harnesses` | 内置 + config 自定义，含 `allowed`（受 read_only 影响） |
| GET | `/api/v1/config/bridge` | 白名单字段 JSON |
| PATCH | `/api/v1/config/bridge` | body: `{ "default_harness", "read_only", ... }` → 写 YAML + 可选 reload |
| GET | `/api/v1/logs/dates` | 可用日期列表 |
| GET | `/api/v1/logs` | `?date=&q=&limit=&offset=` |
| GET | `/api/v1/logs/tail` | SSE（MVP+） |
| GET | `/api/v1/sessions` | codex + cursor 合并视图 |
| POST | `/api/v1/sessions/{kind}/reset` | kind=codex\|cursor |

响应 envelope（与 CLI `--json-output` 风格对齐可选）：

```json
{ "ok": true, "data": { ... }, "error": null }
```

### 4.4 配置写入规则

- 复用 `load_config` / 新增 `save_bridge_config(partial)`：**深合并** `bridge` 子树，不丢 `routes` 等。
- 写文件前 **fcntl 锁**（与 `state.py` 同模式），避免与 bridge 并发读一半。
- PATCH 后若 `bridge.default_harness` 变化 → 默认 **自动 reload**（可 query `reload=false` 调试）。

### 4.5 Bridge 结构化日志（与后管联动）

在 `cli._invoke_listen` / `dispatch` 关键点增加 **可选** `bridge_log.json(event)`：

```json
{"ts":"2026-11-29T03:00:01Z","level":"info","component":"bridge","msg":"就绪 harness=codex","fields":{"harness":"codex"}}
```

- 文件：`~/.config/fnotify/logs/bridge.ndjson`
- 按日切割：`bridge.YYYY-MM-DD.ndjson`（后管 `logs/dates` 扫描 glob）
- 文本 `bridge-daemon.log` **保留**，launchd 不重配

### 4.6 安全

| 项 | 措施 |
|----|------|
| 绑定地址 | 默认 `127.0.0.1`；`--host 0.0.0.0` 必须显式 + 警告 |
| 认证 | `bridge.admin.token` 或 env `FNOTIFY_ADMIN_TOKEN`；`Authorization: Bearer` |
| CSRF | 仅 JSON API + 同源；无 cookie 会话首版 |
| 权限 | 不代理飞书 token；不执行用户任意命令 |

### 4.7 与现有脚本关系

| 现有 | 后管 |
|------|------|
| 手改 config.yaml | PATCH API 等价 |
| `launchctl kickstart` | reload 按钮 |
| `tail -f …/bridge-daemon.log` | Logs 页 + SSE |
| `fnotify codex reset` | Sessions API |

`bridge-watch` 继续只管源码；config 变更由后管 reload 负责。

## 5. 前端 UX 要点

- 语言：中文为主，Harness 名保留英文
- 切换 harness：**保存并重载** 一步；失败展示 launchctl stderr
- 日志空状态：提示开启 ndjson 或检查 daemon 是否写 log 路径
- 移动端：次要；桌面浏览器优先

## 6. 实施分期

| 期 | 交付 |
|----|------|
| **P0** | `admin serve`、status、harness PATCH+reload、日志尾 500 行 + 关键字 |
| **P1** | ndjson + 按日筛选、Sessions 列表/reset、Dashboard 指标 |
| **P2** | SSE tail、按日 log 滚动脚本、`com.fnotify.admin` plist |
| **P3** | 派发历史（读 runs.json）、简易图表 |

测试：

- API 单测（mock launchctl、tmp config/log）
-  playwright 可选 smoke：改 harness 字段落盘

## 7. 风险与决策记录

| 风险 | 缓解 |
|------|------|
| 单文件 log 无日内时间 | P1 引入 ndjson；MVP 用文件日 + 全天内容并标注 |
| UI 改配置与 bridge 竞态 | 文件锁 + reload 串行 |
| 误开 0.0.0.0 | CLI 警告 + 默认 token 必填 |

**待定（实现前请你拍板）**：

1. ~~前端技术选型~~ → **已定：Node（Vite + React + TS）**，见 `ADMIN_CONSOLE.implementation.zh.md` §8。
2. 是否 P0 就上 **ndjson**（建议 P0.5 同迭代，一次做对日期筛选）
3. Admin 是否默认随 `install-bridge-daemon.sh` 一起装 plist？

## 8. 相关文档

- 运维：`docs/OPERATIONS.zh.md`
- Harness / read_only：`bridge/dispatch.py`、`bridge/inbound_policy.py`
- 开发流程：仓库 `docs/DEVELOPMENT_WORKFLOW.zh.md`（worktree → develop）

---

**下一步（架构评审通过后）**：在 worktree `feature/fnotify-admin` 实现 P0，目录 `feishu_notify/admin/`。