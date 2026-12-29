---
description: 结束本次会话：更新进度、测试、提交并推送，方便在另一台电脑上继续
---

按顺序完成以下步骤，每步失败就停下来告诉我原因：

1. 运行 `git status`，列出本次会话改动的文件；发现密码、令牌或个人数据时停下来提醒我。
2. 用本机环境运行 `python -m pytest -q`、`python -m ruff check .`、`python -m mypy src`。若失败：修复；修不好就在 `docs/PROGRESS.md` 写明原因，提交信息用 `wip:` 前缀。
3. 按 `PROJECT_RULES.md` 更新 `EXECUTION_LOG.md` 和 `DEVELOPMENT_TODOS.md`。
4. 更新 `docs/PROGRESS.md`：
   - “当前状态”里的日期、设备名（用 `hostname` 获取）、测试结果、停在哪里、下一步；
   - 增删“待验证”事项；
   - 这台设备不在“设备备注”表里时补上。
5. `git add -A`，然后提交。提交信息用一句话概括本次会话的主要改动。
6. `git pull --rebase --autostash`，再 `git push`。如果出现冲突，停下来告诉我，不要强推。
7. 用三行以内告诉我：本次完成了什么、下一步是什么、推送是否成功。

$ARGUMENTS
