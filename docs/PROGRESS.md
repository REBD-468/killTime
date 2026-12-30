# 开发进度（多设备交接）

> 只记录换电脑时需要知道的信息，保持简短。任务清单见 [DEVELOPMENT_TODOS.md](../DEVELOPMENT_TODOS.md)，完整操作历史见 [EXECUTION_LOG.md](../EXECUTION_LOG.md)。

## 当前状态

- **最后更新：** 2026-12-30，设备 `desktop-im0qv1d`（代码在 Linux 工作区开发测试后写回）
- **进度：** M0～M9 已完成
- **测试：** Python 3.12 和 3.13 下均为 414 passed（Linux offscreen）
- **停在：** M9 回放与统计、屏幕适配与鼠标响应优化已实现，待 Windows 实机确认
- **下一步：** 待用户确认：先做局域网对战的 B/S 方式与主程序入口，再做 M10 Windows 发布

## 待验证

- [ ] 在 Windows 上按 `TESTING.md` 第 15 节检查概率 AI 与难度菜单
- [ ] 在 Windows 上按 `TESTING.md` 第 16 节检查人机对战
- [ ] 在 Windows 上按 `TESTING.md` 第 17 节检查历史、回放与统计
- [ ] 在 Windows 上按 `TESTING.md` 第 18 节检查屏幕适配与鼠标响应

## 设备备注

| 设备 | 系统 | Python 环境 | 备注 |
|---|---|---|---|
| `desktop-im0qv1d` | Windows | Python 3.13，项目内 `.venv`，没有 conda | 运行命令用 `.\.venv\Scripts\python` |
| （设备名待补） | Windows | conda 环境 `minesweeper`，Python 3.12 | 项目在 `D:\projects\killTime`；下次 `/handoff` 时补设备名 |
