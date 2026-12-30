# Windows 经典扫雷

使用 Python 3.12/3.13 和 PySide6 开发的 Windows 经典扫雷项目。目前已完成稳定单机版，支持经典与自定义难度、计时、插旗、快速展开、暂停、深色主题、音效、最佳成绩、胜负提示和高 DPI；并可观看 AI 自动游玩、与 AI 对战，回放历史对局并查看统计。

## 操作

- 左键翻开格子，右键插旗或取消旗帜；
- 右键或双击已翻开的数字：周围旗数等于该数字时，翻开其余未插旗的邻格；旗帜插错会踩雷；
- 单机、人机对战和联机客户端操作相同；
- 窗口按屏幕大小自动选择合适尺寸，也可以拉伸或最大化，棋盘随之缩放。

## M3 游戏体验

- 自定义 9～24 行、9～30 列、10～668 雷，雷数同时受棋盘容量限制；
- 按 `P` 暂停/继续，暂停时计时停止且棋盘内容隐藏；
- 经典和深色主题、音效开关、最近难度均会自动保存；
- 初级、中级、高级和不同规格的自定义棋盘分别保存最佳成绩；
- 胜负提示与短暂胜利动画；
- 支持 Windows 100%、125%、150%、200% 常见显示缩放。

默认用户数据位于 `%LOCALAPPDATA%\ClassicMinesweeper\settings.json`。设置使用版本化 JSON 和原子替换写入；文件损坏或包含非法值时自动恢复安全默认值。

## M4 C/S 多人竞技平台（Phase 1：服务器后端）

局域网权威服务器：多名玩家使用同种子、同安全起点的独立棋盘竞速，服务器掌握真相并计算进度、完成时间与排名，客户端只提交动作，无法伪造成绩或棋盘。

启动服务器（局域网演示可用 `--host 0.0.0.0`）：

```bash
python -m pip install -e ".[server]"
python -m minesweeper.server.run --host 127.0.0.1 --port 8765
# 或安装后的命令：
minesweeper-server --host 127.0.0.1 --port 8765
```

主要接口：`POST /api/register`、`/api/login`、`/api/matches`（建赛）、`/api/matches/{id}/join|start|reset|actions`、`GET /api/matches/{id}/board`，以及实时广播权威排名的 `ws://.../ws/matches/{id}?token=...`。

服务器启动后，用浏览器打开 `http://<地址>:<端口>/` 即可进入 **Web 管理与观赛台**：登录、创建比赛、开始/重置，并通过 WebSocket 实时查看各玩家进度与排名。

**PySide6 在线客户端**（登录、加入房间、在线棋盘、实时排名）：

```bash
python -m minesweeper.client.run --server http://127.0.0.1:8765
# 或安装后的命令：
minesweeper-online --server http://127.0.0.1:8765
```

M4 已全部完成：服务器权威后端（Phase 1）、Web 管理台（Phase 2）、PySide6 在线客户端（Phase 3）。

## M5～M7 观看 AI

从“AI → 观看 AI”进入观看模式（会开始新的一局），棋盘下方出现控制面板：

- 开始/暂停/继续、单步、停止，以及 0.5～20 步/秒的速度调节；
- `P` 暂停或继续 AI，`F2` 重新开局；
- 观看期间棋盘不响应鼠标，AI 的成绩不会计入最佳成绩。

在“AI”菜单中选择由谁来玩，切换后会重新开局：

- **逻辑 AI**（默认）：只走能证明的步骤，先翻安全格，再给确定的地雷插旗；无法确定时停在“需要猜测”，不会冒险；
- **简单**：只会避开已证明的雷，其余随机翻；
- **普通**：使用全部单数字规则，推不出来时随机猜；
- **困难**：在普通的基础上，按单个数字估算风险，猜风险最低的格子；
- **专家**：综合所有数字和总雷数精确计算概率，猜风险最低的格子；
- **随机 AI**：随机翻开格子，仅作对照。

各难度 500 局实测胜率：

| AI | 初级 | 中级 | 高级 |
|---|---:|---:|---:|
| 简单 | 35.4% | 0% | 0% |
| 普通 | 80.8% | 46.0% | 1.6% |
| 困难 | 86.4% | 59.4% | 2.2% |
| 专家 | 95.8% | 85.6% | 49.0% |

“AI → 专家思考上限”可设为 0.2、1 或 3 秒，超时的部分改用估算。经典难度通常只需几毫秒，用不到上限。

面板会显示每一步的推理依据，棋盘上用橙色边框标出目标格。

自定义 AI 实现 `minesweeper.ai.MinesweeperAgent` 即可，它只能收到棋盘尺寸、雷数和公开棋盘状态，不含种子和雷位。主窗口在后台线程调用 `choose_action`，耗时较长的 AI 应在循环中检查 `token.cancelled`。

## M8 人机对战

从“AI → 人机对战”打开对战窗口，选择棋盘、AI 难度和速度后开始：

- 你和 AI 各玩一块完全相同的棋盘，倒计时后从同一个安全起点出发；
- 先翻开全部安全格者获胜，踩雷立即判负，前后相差 0.05 秒以内算平局；
- 对战中看不到 AI 的棋盘，只显示进度，因为双方雷位相同；结束后揭晓；
- `P` 暂停或继续，暂停时双方棋盘都会隐藏；“放弃”算 AI 获胜；
- 比分在对战窗口关闭前一直累计，对战成绩不计入最佳成绩；中途关闭窗口的对局作废。

每局结束后自动存入历史记录，可回放双方每一步。

## M9 历史、回放与统计

从“游戏 → 历史与统计”打开：

- **历史对局**：列出最近 500 局单机、观看 AI 和人机对战，选中一局查看种子、AI 设置等详情，双击或点“回放”重放；
- **回放**：播放、暂停、单步前进后退、拖动进度、跳到开头或结尾、0.5～8 倍速；超过 2 秒的停顿按 2 秒播放。快捷键：空格、←、→、Home、End；
- **统计**：你和各档 AI 的胜率、平均与最快完成时间、平均步数、连胜，以及 AI 的确定性动作比例和猜测成功率。

只记录玩到结束的对局，中途重开的不算；逻辑 AI 停在“需要猜测”会记录，但不算胜利。联机对局由服务器管理，不在此记录。

记录保存在 `%LOCALAPPDATA%\ClassicMinesweeper\history.db`（SQLite）。M8 期间保存在 `battles\` 的 JSON 日志会自动导入，原文件保留。数据库无法写入时，对局暂存到 `pending\`，恢复后自动补录；数据库损坏时改名保留，并新建一个。

## 环境

任选一种。

venv（Python 3.12 或 3.13，PowerShell，无需激活）：

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]"
```

之后把本文档命令里的 `python` 换成 `.\.venv\Scripts\python`；或先运行 `.\.venv\Scripts\Activate.ps1` 激活环境，再直接使用 `python`。

conda（Python 3.12）：

```bash
conda activate minesweeper
python -m pip install -e ".[dev]"
```

## 多设备开发

仓库是唯一的同步渠道。用 Claude Code 打开项目时会自动拉取最新代码；换电脑后运行 `/resume` 接着做，离开前运行 `/handoff` 更新进度、测试、提交并推送。交接信息见 [docs/PROGRESS.md](docs/PROGRESS.md)。

## 启动

```bash
python -m minesweeper
```

也可以使用安装后的命令：

```bash
minesweeper
```

## 开发检查

```bash
python -m pytest
python -m ruff check .
python -m ruff format --check .
python -m mypy src
```

详细测试命令和人工验证步骤见 [TESTING.md](TESTING.md)。

项目进度见 [DEVELOPMENT_TODOS.md](DEVELOPMENT_TODOS.md)，执行记录见 [EXECUTION_LOG.md](EXECUTION_LOG.md)，开发规则见 [PROJECT_RULES.md](PROJECT_RULES.md)。
