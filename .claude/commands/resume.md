---
description: 在这台电脑上接着之前的开发进度继续
---

1. 运行 `git pull --ff-only`（若失败，先报告原因，不要强推或丢弃改动）。
2. 阅读 `docs/PROGRESS.md`、`PROJECT_RULES.md` 和 `DEVELOPMENT_TODOS.md` 中的当前里程碑。
3. 确定本机的 Python 环境：用 `hostname` 查设备名，对照 `docs/PROGRESS.md` 的“设备备注”。表里没有这台设备时，项目内有 `.venv` 就用它，没有就按 `README.md` 创建。不要装进系统 Python 或 conda 的 base 环境。
4. 用该环境运行 `python -m pip install -e ".[dev]"`，补齐缺少的依赖（已安装的会自动跳过）。失败时报告原因并停下，不要跳过版本限制。
5. 用该环境运行 `python -m pytest -q`。
6. 用五行以内告诉我：当前进度、上次停在哪里、依赖和测试是否正常、这台设备能做哪些“待验证”事项、建议本次先做什么。等我确认后再开始改代码。

$ARGUMENTS
