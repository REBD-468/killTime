# 扫雷项目开发约束

## 多设备同步

本项目在多台电脑上用 Claude Code 开发，仓库是唯一的同步渠道。

- **会话开始：** SessionStart hook 自动执行 `git pull --ff-only`；失败时先处理，不要强推或丢弃改动。然后阅读 [docs/PROGRESS.md](docs/PROGRESS.md)，也可以运行 `/resume`。
- **会话结束：** 运行 `/handoff`，更新进度、测试、提交并推送。做到一半也要提交（用 `wip:` 前缀），不要把改动只留在一台电脑上。
- 各设备的 Python 环境不同（venv 或 conda），见 `docs/PROGRESS.md` 的“设备备注”。

## 开发规则

本项目的开发工作必须遵循以下规则：

1. 开始工作前阅读 [PROJECT_RULES.md](PROJECT_RULES.md) 和 [DEVELOPMENT_TODOS.md](DEVELOPMENT_TODOS.md)。
2. 所有实际执行过的项目操作必须如实记录到 [EXECUTION_LOG.md](EXECUTION_LOG.md)，包括成功、失败、跳过、测试和验证结果。
3. 任务进度发生变化时，必须立即更新 [DEVELOPMENT_TODOS.md](DEVELOPMENT_TODOS.md) 中的 TODO、里程碑状态和完成度。
4. 收到新需求时，必须更新需求变更记录和受影响的 TODO，并在执行日志中记录处理情况。
5. TODO 只有在实现、必要验证和文档同步均完成后才能标记为完成。
6. 每轮工作结束前，检查执行日志和开发进度文档是否已同步。

详细规范以 [PROJECT_RULES.md](PROJECT_RULES.md) 为准。