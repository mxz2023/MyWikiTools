# fnotify Web 后管 — 落地方案

> 关联：[设计](./ADMIN_CONSOLE.design.zh.md) · [Canvas 交互原型](file:///Users/gemini/.cursor/projects/Users-gemini-Code-MyWikiTools/canvases/fnotify-admin-prototype.canvas.tsx)  
> 分支：`feature/fnotify-admin` worktree → 验收后合入 `develop`

## 1. 交付定义

**一句话**：在本机 `127.0.0.1` 提供 `fnotify admin serve`，用浏览器完成 **Harness 切换 + Bridge 重载 + 日志按日查看 + 会话重置**，行为与 Canvas 原型一致，数据来自真实 `config.yaml` / launchd / 日志文件。

**默认技术选型（已拍板，可按你改口）**

| 项 | 选择 | 理由 |
|----|------|------|
| 后端 | **FastAPI** + **uvicorn** | 与现有 Python 包一体；SSE 易做 |
| 前端 | **Node：Vite + React + TypeScript**（`admin-ui/`） | 你已指定 Node；五页 SPA + 组件化，对齐 Canvas 交互 |
| 日志 | **P0 文本 log**；**P0.5 同迭代加 ndjson** | 按日筛选依赖 `ts` |
| Admin 常驻 | **与 bridge 同装** `com.fnotify.admin` launchd | `install-bridge-daemon.sh` 一次装两个 Agent |

**Node 环境**：`admin-ui/` 使用 **Node 20+**、`npm`（或 `pnpm`，仓库内统一用一种并写入 `package.json` `packageManager`）。

## 2. 仓库与流程

```bash
# 已存在
cd /Users/gemini/Code/MyWikiTools/.worktrees/fnotify-admin
# 开发、pytest、pip install -e ".[admin,dev]"
# 验收后 merge develop → worktree-finish
```

**禁止**：在主仓 `develop` 根目录直接大块开发（见 `repo-development-workflow.mdc`）。

**合入 develop 前清单**：

- [ ] `pytest` 全绿（含新增 `tests/test_admin_*.py`）
- [ ] `cd admin-ui && npm ci && npm run build` 成功
- [ ] `OPERATIONS.zh.md` 增加「后管」一节（含 Node 构建步骤）
- [ ] `install-bridge-daemon.sh` 文档提及 admin（P1 再改脚本自动装 admin plist）

## 3. 模块拆分与文件清单

### 3.1 新增包 `feishu_notify/admin/`

| 文件 | 职责 |
|------|------|
| `__init__.py` | 导出 `create_app` |
| `app.py` | FastAPI app、挂载 `/admin` 静态、路由注册 |
| `auth.py` | `FNOTIFY_ADMIN_TOKEN` / `bridge.admin.token`；`Depends` 校验 |
| `envelope.py` | `{ ok, data, error }` 统一 JSON |
| `bridge_control.py` | `launchctl print` 解析状态；`kickstart` / `bootout` |
| `config_store.py` | `save_bridge_config(partial)` + 文件锁；白名单字段 |
| `harness_api.py` | 复用 `dispatch.configured_harness_names`、`default_harness`、`inbound_read_only` |
| `logs_reader.py` | 读 `LOG_DIR`；ndjson 按 `ts` 过滤；文本 log 回退 |
| `sessions_api.py` | 读 codex/cursor sessions；调 `clear_thread` / cursor 等价 |
| `structured_log.py` | **桥接侧**写 ndjson（也可放 `bridge/`，见 §4） |
| `static/dist/` | **`npm run build` 产物**（`.gitignore` 源外忽略；发布前 build 进 wheel） |
| `spa.py` | 挂载 `StaticFiles` + SPA `index.html` fallback |

### 3.1b 前端工程 `tools/feishu-notify-cli/admin-ui/`

| 路径 | 职责 |
|------|------|
| `package.json` | scripts：`dev` / `build` / `typecheck` |
| `vite.config.ts` | `base: '/admin/'`；dev `proxy: { '/api': 'http://127.0.0.1:8787' }` |
| `src/main.tsx` | 入口 |
| `src/App.tsx` | 侧栏布局 + React Router |
| `src/pages/` | `Dashboard`, `Control`, `Logs`, `Sessions`, `Advanced` |
| `src/api/client.ts` | `fetch('/api/v1/...')` + Bearer token |
| `src/components/` | `Sidebar`, `StatCard`, `LogTable`, `Toast` |
| `tsconfig.json` | strict |

**样式**：CSS Modules 或 Tailwind（二选一，P0 建议 **CSS Modules**，少依赖）。视觉对齐 Canvas / 静帧 mockup，不引 emoji 图标库。

### 3.2 修改现有文件

| 文件 | 改动 |
|------|------|
| `pyproject.toml` | `admin = ["fastapi", "uvicorn"]`；`[tool.hatch.build]` 包含 `admin/static/dist/**`（build 后） |
| `.gitignore` | `admin-ui/node_modules`, `src/feishu_notify/admin/static/dist`（或提交 dist 二选一，**推荐 CI build 不提交 dist**） |
| `admin-ui/.gitignore` | `node_modules`, `dist` |
| `cli.py` | `admin_app = typer.Typer()` → `admin serve` |
| `config.py` | `DEFAULT_CONFIG.bridge.admin`：`token`, `host`, `port`；`save_config` 辅助 |
| `constants.py` or 新 `paths.py` | `LOG_DIR = CONFIG_DIR / "logs"` |
| `cli._invoke_listen` + `dispatch` | 调用 `structured_log.emit(...)` 关键点 |
| `docs/OPERATIONS.zh.md` | 后管启停、token、安全说明 |

### 3.3 测试

| 文件 | 覆盖 |
|------|------|
| `tests/test_admin_config_store.py` | 白名单 PATCH、read_only+harness 校验、锁 |
| `tests/test_admin_harness.py` | shell 在 read_only 下拒绝 |
| `tests/test_admin_logs.py` | ndjson 过滤、空日、关键字 |
| `tests/test_admin_api.py` | `TestClient` health、harnesses、401 |

`bridge_control` 用 `unittest.mock` 假 `subprocess`，不测真 launchctl。

## 4. 实施分期（可执行 WBS）

### 阶段 P0 — 能用（约 1–2 天）

**目标**：Control + Status + 文本日志尾；满足验收 1、2、4、5 的 subset。

1. **依赖与 CLI**
   - `pip install -e ".[admin]"`
   - `fnotify admin serve --port 8787`
2. **config_store**
   - 白名单：`bridge.default_harness`, `bridge.read_only`, `bridge.workspace`（只读 GET）
   - PATCH 后 `reload=True` 默认 kickstart
3. **bridge_control**
   - `GET /api/v1/bridge/status`：`running`/`not_loaded`、从 config 读 harness/workspace
   - `POST /api/v1/bridge/reload`
4. **harnesses API**
   - `GET /api/v1/harnesses`：`[{id, label, allowed}]`
5. **admin-ui 脚手架 + 两页**
   - `npm create vite@latest` → React + TS；Router：`/admin`, `/admin/control`, …
   - **P0 页面**：`Control` + `Dashboard`（占位指标即可）
   - Control：Select + Switch +「保存并重载」→ `PATCH /api/v1/config/bridge`
6. **日志（文本）**
   - `GET /api/v1/logs?tail=500&q=` 读 `bridge-daemon.log`
   - Logs 页（P0 可壳子 + P0.5 接 API）：tail + 搜索

**P0 不做**：SSE、stop/start bridge、Advanced 写多个字段。

### 阶段 P0.5 — 日志按日（与 P1 前端合批亦可）

1. **structured_log.py** + 在 bridge 入口/dispatch 结果打点
   - 事件：`bridge.ready`, `dispatch.start`, `dispatch.end`, `dispatch.error`
   - 写入 `logs/bridge.YYYY-MM-DD.ndjson`
2. **logs_reader** 优先 ndjson；`GET /logs/dates` glob
3. Logs 页：日期选择器 + 级别过滤

### 阶段 P1 — 五页完整 + 会话（约 1 天）

1. Dashboard：status + 今日派发计数（从 ndjson 聚合）
2. Sessions：列表 + `POST reset`（codex/cursor）
3. Advanced：token 显示/轮换说明；codex/cursor 路径只读；链到文档
4. ~~单独 admin plist~~ → **已并入** `install-bridge-daemon.sh`（bridge + admin 同时 bootstrap/kickstart）

### 阶段 P2 — 体验（按需）

- `GET /api/v1/logs/tail` SSE
- 按日滚动 `bridge-daemon.log`（logrotate 或自写 rotate）
- 派发历史 runs.json 只读表

## 5. API 与 UI 映射（实现时对照 Canvas）

| Canvas 交互 | API / 后端 |
|-------------|------------|
| 侧栏换页 | React Router `NavLink` |
| Harness Select | `PATCH /api/v1/config/bridge` + `reload` |
| 只读 Toggle | 同上；校验禁止 shell |
| 保存提示 | 响应 `data.reloaded: true` → 前端 Toast |
| 日志筛选 | `GET /api/v1/logs?date=&level=&q=` |
| 会话 Tab | `GET /api/v1/sessions?kind=codex` |
| 重置会话 | `POST /api/v1/sessions/codex/reset` body `{chat_id?}` |

## 6. 配置模型扩展

```yaml
bridge:
  admin:
    enabled: true          # 仅文档语义；serve 子命令即启用
    host: "127.0.0.1"
    port: 8787
    token: ""              # 空则仅允许本机无鉴权（P0）或强制随机生成（推荐 P1）
```

**P0 安全**：默认 `127.0.0.1`；若设置 `token` 则所有 `/api/*` 需 Bearer。

## 7. Bridge 结构化日志插入点

| 位置 | 事件 | fields |
|------|------|--------|
| `cli._invoke_listen` 就绪行后 | `bridge.ready` | harness, workspace |
| `dispatch` 入口 | `dispatch.start` | run_id, prompt_preview |
| `dispatch` 返回 | `dispatch.end` | ok, exit_code, harness |
| `except` 派发异常 | `dispatch.error` | message |

实现注意：`emit` 必须 **非阻塞、吞异常**，不能拖慢飞书路径。

## 8. 前端结构（Node / Vite SPA）

### 8.1 路由（浏览器）

```text
/admin                   → Dashboard
/admin/control           → Control
/admin/logs              → Logs
/admin/sessions          → Sessions
/admin/advanced          → Advanced
```

React Router `basename="/admin"`；FastAPI 对非 `/api` 请求返回 `index.html`（SPA fallback）。

### 8.2 静态资源与 API

```text
/admin/assets/*          → Vite build（JS/CSS）
/api/v1/*                → FastAPI JSON（CORS 默认关闭；同源由 serve 一体提供）
```

### 8.3 开发双进程

| 终端 | 命令 |
|------|------|
| A | `fnotify admin serve --port 8787`（仅 API，可不挂载 dist） |
| B | `cd admin-ui && npm run dev`（Vite :5173，`/api` 代理到 8787） |

浏览器开发期打开 **Vite 地址**；验收 / 生产只开 **`fnotify admin serve`**（需先 `npm run build`，输出到 `src/feishu_notify/admin/static/dist`）。

可选 P1：`fnotify admin dev` 子命令用 `subprocess` 同时起 uvicorn + vite（文档化即可，非 P0 必须）。

### 8.4 发布进 Python 包

```bash
cd tools/feishu-notify-cli/admin-ui
npm ci && npm run build   # outDir 指向 ../src/feishu_notify/admin/static/dist
pip install -e ".[admin]"
fnotify admin serve       # 打开 http://127.0.0.1:8787/admin/
```

`vite.config.ts` 示例要点：`build.outDir: '../src/feishu_notify/admin/static/dist'`、`base: '/admin/'`。

## 9. 运维命令（落地后）

日常统一 **`fnotify monitor`**（安装/启停/状态/日志/open 均覆盖 Bridge + Admin，带 `hints`）：

```bash
pip install -e ".[admin]"
fnotify monitor install --workspace ~/Code/MyWikiTools
fnotify monitor status --json-output   # Agent 解析
fnotify monitor restart | fnotify monitor open | fnotify monitor logs -n 50
```

前端开发：`admin-ui/npm run dev`；发布：`npm run build` 后 `fnotify monitor restart`。

## 10. 风险与对策

| 风险 | 对策 |
|------|------|
| launchctl 解析不稳 | 只看 `state = running` + `program` 匹配 `feishu_notify` |
| 写 config 与 bridge 竞态 | `config.yaml.lock` + 短临界区 |
| ndjson 暴涨 | 按日文件；保留 30 天（P2 清理任务） |
| 忘记 build 导致 /admin 空白 | `serve` 启动时检测 `static/dist/index.html`，缺失则 stderr 明确提示 |
| 前端依赖漂移 | `admin-ui/package-lock.json` 入库；合入前 `npm ci` |

## 11. 验收对照（design §3.7）

| # | 阶段 |
|---|------|
| 1 打开 /admin、token | P0 + P1 token |
| 2 切 harness 10s 内生效 | P0 |
| 3 日志按日 + message_id | P0.5 |
| 4 read_only 禁 shell | P0 |
| 5 只改 ~/.config/fnotify | P0 代码审查 |

## 12. 建议执行顺序（本周）

1. **Day 1 AM**：`config_store` + `bridge_control` + API tests  
2. **Day 1 PM**：`admin-ui` 脚手架 + FastAPI + SPA fallback；**Control** 页联调  
3. **Day 2 AM**：structured_log + logs API；**Logs** 页  
4. **Day 2 PM**：Dashboard / Sessions / Advanced + `npm run build` 验收 + 文档 + pytest  

你回复 **「按落地方案做 P0」** 后，Agent 在 `feature/fnotify-admin` worktree 从 `config_store.py` 开始提交（小步 commit，不 push 除非你要求）。

---

## 附录：与 Canvas 原型的差异

| Canvas | 真实后管 |
|--------|----------|
| 示意数据 | ndjson + launchctl + yaml |
| useCanvasState | 服务端 state + 浏览器无持久（除 token 输入） |
| 图表 | P1 从 ndjson 聚合 |

Canvas 保留为产品原型；实现以本文 + `ADMIN_CONSOLE.design.zh.md` 为准。