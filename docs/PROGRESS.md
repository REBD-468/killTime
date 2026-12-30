# 开发进度（多设备交接）

> 只记录换电脑时需要知道的信息，保持简短。任务清单见 [DEVELOPMENT_TODOS.md](../DEVELOPMENT_TODOS.md)，完整操作历史见 [EXECUTION_LOG.md](../EXECUTION_LOG.md)。

## 当前状态

- **最后更新：** 2026-12-30，设备 `desktop-im0qv1d`（代码在 Linux 工作区开发测试后写回）
- **进度：** M0～M9 已完成，另完成 M4 Phase 4 局域网网页对战
- **测试：** Python 3.12 和 3.13 下均为 443 passed（Linux offscreen）
- **停在：** 局域网网页对战已实现，待 Windows 与真实手机确认
- **下一步：** M10 Windows 发布（需要在 Windows 实机上打包和测试）

## 待验证

- [ ] 在 Windows 上按 `TESTING.md` 第 15 节检查概率 AI 与难度菜单
- [ ] 在 Windows 上按 `TESTING.md` 第 16 节检查人机对战
- [ ] 在 Windows 上按 `TESTING.md` 第 17 节检查历史、回放与统计
- [ ] 在 Windows 上按 `TESTING.md` 第 18 节检查屏幕适配与鼠标响应
- [ ] 按 `TESTING.md` 第 19 节用手机和电脑检查局域网对战

## 注意

- 2026-12-30 起依赖有新增，拉取后需重新运行 `python -m pip install -e ".[dev]"`。

## 设备备注

| 设备 | 系统 | Python 环境 | 备注 |
|---|---|---|---|
| `desktop-im0qv1d` | Windows | Python 3.13，项目内 `.venv`，没有 conda | 运行命令用 `.\.venv\Scripts\python` |
| （设备名待补） | Windows | conda 环境 `minesweeper`，Python 3.12 | 项目在 `D:\projects\killTime`；下次 `/handoff` 时补设备名 |
