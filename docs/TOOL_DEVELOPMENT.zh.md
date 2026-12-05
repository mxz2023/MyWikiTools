# 工具开发在哪里做？

总流程（worktree → develop → 你验收 → master）见 **[DEVELOPMENT_WORKFLOW.zh.md](./DEVELOPMENT_WORKFLOW.zh.md)**。

新工具在 **本仓库内** 的 **`.worktrees/<工具名>`** 开发，不要堆在 `develop` / `master` 主工作区根目录。

## 位置与分支

| 项 | 约定 |
|----|------|
| Worktree 路径 | `MyWikiTools/.worktrees/<工具名>`（仅此一处，不在 `Code/` 外并列建目录） |
| 集成分支 | **`develop`**（PR 目标） |
| 发布 | `develop` → `master` |

```bash
git worktree list
# …/MyWikiTools/.worktrees/ictrl-app-sync  [cursor/ictrl-app-sync]
```

## 收尾

功能做完后，立刻在主仓、当前分支为 **`develop`** 时执行。脚本会先合并该本地分支，再卸工作目录、删除本地分支、清理过期跟踪；任一步失败即停：

```bash
git checkout develop
./scripts/worktree-finish.sh <工具名>
git push origin develop
```

Cursor 规则在 **仓库根** `.cursor/rules/tool-worktree-development.mdc`（维护在 `develop`）；任意 `.worktrees/<工具>` worktree 打开后同样生效。工具分支勿长期独占规则改动，应合入 `develop` 后对全员 worktree 可见。