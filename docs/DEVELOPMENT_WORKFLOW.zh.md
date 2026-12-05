# MyWikiTools 开发流程

目标：**新功能在独立 worktree 里开发与验证，不影响线上默认分支上的现有功能**；集成到 `develop` 后由维护者验收；稳定后再进 `master`。

## 分支

| 分支 | 含义 |
|------|------|
| `master` | 对外默认稳定（如 `pipx install …@master`） |
| `develop` | 日常集成；可多特性并存，但每项应先在自己的 worktree 验证后再合入 |
| `cursor/<名>` | 在 Cursor 里做的单项改动（新功能、修缺陷、规则都一样） |
| `codex/<名>` | 在 Codex 里做的单项改动 |

新分支只按**当时用的助手**起前缀：Cursor 用 `cursor/<名>`，Codex 用 `codex/<名>`。`<名>` 与目录 `.worktrees/<名>` 相同，前缀不写进目录名。不要再新建 `tool/`、`feature/`、`fix/`。已经存在的这三类分支可以继续做到合并结束。

## 标准路径

```mermaid
flowchart LR
  WT[.worktrees/slug 开发+自测]
  DEV[develop 集成]
  YOU[你验收]
  MAS[master 发布]
  WT -->|worktree-finish.sh| DEV
  DEV --> YOU
  YOU -->|确认无问题| MAS
```

1. **`git fetch`**，从 **`origin/develop`** 创建 worktree 与分支。
2. 在 **`.worktrees/<slug>`** 内完成实现、文档、测试。
3. 在主仓检出 **`develop`**，运行 `worktree-finish.sh`。脚本按顺序做四步，任一步失败就停：
   1. 把这一条本地分支合并进 `develop`（`cursor/<slug>`、`codex/<slug>`，或已有的 `tool/`、`feature/`、`fix/`；同时存在多条则停）
   2. 卸掉 `.worktrees/<slug>`（目录有未提交改动会停，不会强行删）
   3. 删除这条本地分支
   4. 清理过期的远端跟踪分支
4. **你在 develop 环境做最后验证**（真实配置、daemon、联调等）。
5. 全部满意后 **`develop` → `master`**，再按需打 tag / 安装发布。

功能做完后，**同一次操作里必须跑完收尾**，不能停在「代码还在 worktree 里」：

```bash
git checkout develop
./scripts/worktree-finish.sh <slug>   # 合并 → 卸目录 → 删本地分支 → 清理跟踪；失败即停
git push origin develop               # 脚本成功后再推
```

不要用手动 `git merge`、删目录或 `git branch -d` 代替这个脚本。推远端仍在脚本之外。

## Worktree 约定

| 项 | 约定 |
|----|------|
| 路径 | 仅 `MyWikiTools/.worktrees/<slug>` |
| 打开方式 | Cursor / 终端以该目录为项目根 |
| 分支名 | Cursor：`cursor/foo` → `.worktrees/foo`；Codex：`codex/foo` → `.worktrees/foo` |

新工具详见 [TOOL_DEVELOPMENT.zh.md](./TOOL_DEVELOPMENT.zh.md)。

## 隔离与低耦合

- 单 worktree 只交付**一件事**；禁止「顺便改一圈」无关目录。
- 新 Agent / 新 CLI：**加** `harnesses/<名>` 或新 `tools/<名>`，少改 `bridge/dispatch` 的分支逻辑。
- 改 `pipeline`、`config`、共享 scene 前，评估对所有工具的影响并补测试。
- 合入 develop 前至少跑：`cd tools/<相关工具> && python -m pytest -q`（或该工具文档中的检查命令）。

## Agent / Cursor

仓库根 `.cursor/rules/repo-development-workflow.mdc` 对全仓生效；`tool-worktree-development.mdc` 补充 `tools/**` 细节。在 worktree 里打开项目时，规则与主仓一致（规则文件在 Git 里，不随 worktree 目录复制）。

## 与 release 的关系

- **日常开发**：只碰 `develop` 与当前这条 `cursor/` 或 `codex/` 分支。
- **发布**：仅在你验收 develop 后合并 `master`。紧急修复也走当前助手的前缀（`cursor/<名>` 或 `codex/<名>`），仍建议先进 develop 短测再进 master（除非你指定直接修 master）。