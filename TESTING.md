# 测试方法

本文档说明如何在 Windows 上验证 M0～M3（项目骨架、扫雷核心、经典界面及单机体验）M4（C/S 多人竞技：服务器后端、Web 管理台与 PySide6 在线客户端）以及 M5（AI 接口与观看模式）。

## 1. 准备环境

支持 Python 3.12 和 3.13。在 PowerShell 或 VS Code 终端中进入项目目录，然后任选一种方式。

### venv

venv（Python 3.12 或 3.13，PowerShell，无需激活）：

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]"
```

如果找不到 `py`，把 `py -3.13` 换成 `python`。之后把本文档命令里的 `python` 换成 `.\.venv\Scripts\python`，或先激活环境：

```powershell
.\.venv\Scripts\Activate.ps1
```

### conda

```bash
conda activate minesweeper
python -m pip install -e ".[dev]"
```

### 确认解释器

```bash
python --version
python -c "import sys; print(sys.executable)"
```

预期版本为 3.12 或 3.13，路径位于项目的 `.venv` 或 conda 的 `minesweeper` 环境中。

## 2. 一键执行全量测试

```bash
python -m pytest
```

当前预期结果：

```text
157 passed
```

测试包括：

- 39 项扫雷核心测试；
- 8 项持久化测试；
- 42 项 UI 与窗口测试（含在线客户端与 AI 观看模式）；
- 27 项 AI 接口与随机 AI 测试；
- 4 项 DPI 隔离子进程测试；
- 1 项应用启动冒烟测试；
- 36 项 C/S 测试（账号、比赛管理器、REST/WebSocket、Web 管理台、在线 HTTP 客户端）。

## 2b. M4 服务器后端测试

安装服务器依赖后运行服务器专项测试：

```bash
python -m pip install -e ".[dev]"
python -m pytest tests/server -v
```

当前预期结果：

```text
36 passed
```

服务器测试覆盖：

- 账号注册、登录、令牌、密码哈希与用户名/密码校验；
- 同种子+固定安全起点使所有玩家棋盘一致且可复现；
- 房主开始/重置、加入时机、非法动作与终局锁定；
- 优先完成者排名在前且完成时间可比较；
- REST 全流程、受保护接口需令牌、非房主不能开始；
- 客户端注入 `score/ranking` 等字段被忽略（无法伪造成绩）；
- WebSocket 在动作后广播权威快照、非法令牌被拒；
- Web 管理台页面在 `/` 返回 HTML，且受保护 API 仍需令牌；
- 在线 HTTP 客户端（`ArenaClient`）完整对局至胜利、棋盘往返一致、未登录拒绝、401 透传、WebSocket URL 带令牌。

人工运行真实服务器（可选，局域网演示用 `--host 0.0.0.0`）：

```bash
python -m minesweeper.server.run --host 127.0.0.1 --port 8765
```

随后用任意 HTTP 客户端依次 `POST /api/register`、`/api/login`、`/api/matches`、`/api/matches/{id}/start`、`/api/matches/{id}/actions`，并以 `ws://127.0.0.1:8765/ws/matches/{id}?token=...` 订阅实时排名。

### Web 管理台人工验证

1. 启动服务器后，用浏览器打开 `http://127.0.0.1:8765/`；
2. 在“账号”面板注册并登录（用户名 3～20 位，密码至少 6 位）；
3. 填写行/列/雷并“创建比赛”，在列表中点击该比赛；
4. 点击“开始”，排名表应出现各玩家进度条；
5. 另开一个浏览器标签以第二个账号登录、加入同一比赛并翻开格子，观察第一个标签的排名随 WebSocket 实时刷新；
6. “重置”后比赛回到 lobby，棋盘与进度清零。

### PySide6 在线客户端人工验证

```bash
python -m minesweeper.client.run --server http://127.0.0.1:8765
```

1. 服务器运行后启动上述命令，在登录页注册并登录；
2. 在大厅创建比赛或选中已有比赛，点击“加入并进入”；
3. 房主点击“开始”，棋盘显示服务器揭示的统一安全起点；
4. 左键翻开、右键插旗、双击快速展开，动作经服务器往返后棋盘与右侧排名随权威快照刷新；
5. 可多开客户端用不同账号加入同一比赛，观察排名随各方进度实时变化。

## 3. M2～M3 UI 自动化测试

```bash
python -m pytest tests/ui tests/test_app.py -v
```

当前预期结果：

```text
43 passed
```

UI 测试覆盖：

- 格子左键翻开信号；
- 格子右键插旗信号；
- 左键双击快速展开信号；
- 隐藏格、空白格、数字和旗帜显示；
- 数字 1～8 的颜色配置；
- 失败后显示全部地雷；
- 踩中地雷的红色突出显示；
- 错误旗帜显示；
- 游戏结束后棋盘锁定；
- 雷数和计时器初始值；
- 首次翻开后启动计时；
- 右键插旗后更新雷数；
- 笑脸按钮重新开始；
- F2 重新开始；
- 初级、中级和高级难度切换；
- 难度切换后窗口和棋盘尺寸变化；
- 胜利、失败表情；
- 初级、中级和高级均可通过 UI 完成整局。

## 4. 核心规则与覆盖率

```bash
python -m pytest tests/core --cov=minesweeper.core --cov-report=term-missing --cov-fail-under=90
```

当前预期：

- 39 项核心测试全部通过；
- 核心覆盖率不低于 90%；
- 当前实测覆盖率为 98.83%。

核心测试验证：

- 难度参数校验和三种经典难度；
- 首次点击延迟布雷和安全保护区；
- 小型高密度棋盘的首击安全降级策略；
- 固定种子的可复现性；
- 角落、边缘和内部格的邻雷数；
- 单格翻开和空白区域 BFS 展开；
- 插旗、取消旗帜及非法动作拒绝；
- 胜利、踩雷失败和终局锁定；
- 数字格快速展开及错误旗帜触雷；
- 游戏进行中不泄露地雷答案；
- 失败后仅为终局展示公开地雷位置；
- 核心模块不依赖 PySide6。

## 5. 运行指定测试

棋盘生成和首次点击：

```bash
python -m pytest tests/core/test_generation.py -v
```

游戏动作：

```bash
python -m pytest tests/core/test_actions.py -v
```

胜负与快速展开：

```bash
python -m pytest tests/core/test_outcomes.py -v
```

公开状态与未来 AI 公平性边界：

```bash
python -m pytest tests/core/test_public_state.py -v
```

棋盘格鼠标输入：

```bash
python -m pytest tests/ui/test_cell_button.py -v
```

棋盘显示：

```bash
python -m pytest tests/ui/test_board_widget.py -v
```

主窗口、计时、难度与完整对局：

```bash
python -m pytest tests/ui/test_main_window.py -v
```

应用启动冒烟测试：

```bash
python -m pytest tests/test_app.py -v
```

## 6. 代码质量检查

代码规范：

```bash
python -m ruff check .
```

格式检查：

```bash
python -m ruff format --check .
```

严格类型检查：

```bash
python -m mypy src
```

依赖完整性：

```bash
python -m pip check
```

如果只需要修复代码格式，可以执行：

```bash
python -m ruff format .
```

## 7. 完整质量门禁

在 Git Bash 中可以一次执行：

```bash
python -m pytest tests/core --cov=minesweeper.core --cov-report=term-missing --cov-fail-under=90 && \
python -m pytest && \
python -m ruff check . && \
python -m ruff format --check . && \
python -m mypy src && \
python -m pip check
```

所有命令都成功才表示 M0～M3 完整自测通过。

## 8. 启动游戏

```bash
python -m minesweeper
```

也可以使用安装后的命令：

```bash
minesweeper
```

## 9. M2 人工测试清单

### 主界面

1. 启动后确认标题是“经典扫雷”；
2. 确认默认棋盘为初级 9×9、10 雷；
3. 左侧雷数显示 `010`，右侧时间显示 `000`；
4. 中间显示笑脸按钮；
5. 确认窗口大小与棋盘匹配，没有裁切或大面积空白。

### 左键与计时

1. 左键点击任意隐藏格；
2. 确认首次点击不会踩雷；
3. 如果点到空白区域，确认连续空白格自动展开；
4. 确认数字使用不同颜色显示；
5. 确认首次有效翻开后计时器开始递增。

### 右键旗帜

1. 右键点击隐藏格；
2. 确认格子显示红色旗帜；
3. 确认剩余雷数减少 1；
4. 再次右键同一格，确认旗帜取消且雷数恢复；
5. 确认已插旗格不能通过左键翻开。

### 快速展开

1. 找到一个已翻开的数字格；
2. 在其周围插入与数字数量相同的旗帜；
3. 双击该数字格；
4. 确认其余隐藏邻格被快速展开；
5. 如果旗帜位置错误，确认快速展开可能踩雷。

### 重新开始

1. 进行若干翻开和插旗操作；
2. 点击笑脸按钮；
3. 确认棋盘、雷数、时间和表情全部复位；
4. 再次操作后按 F2；
5. 确认也能完整复位。

### 难度菜单

从“游戏”菜单依次选择：

- 初级：9×9，10 雷；
- 中级：16×16，40 雷；
- 高级：16×30，99 雷。

每次切换后确认：

1. 棋盘尺寸正确；
2. 雷数正确；
3. 时间归零；
4. 棋盘重新生成；
5. 窗口自动适应棋盘大小。

### 胜利与失败

- 胜利后确认笑脸变为墨镜表情、计时停止、棋盘不能继续操作；
- 踩雷后确认笑脸变为失败表情、计时停止；
- 确认所有地雷显示出来；
- 确认踩中的雷以红色突出；
- 确认错误旗帜以叉号标识；
- 确认游戏结束后不能继续修改棋盘。

## 10. M3 专项自动测试

持久化：

```bash
python -m pytest tests/persistence -v
```

预期 `8 passed`，覆盖默认设置、往返保存、分难度成绩、仅更快成绩覆盖、损坏 JSON 恢复、非法难度恢复、原子替换和测试数据目录覆盖。

M3 UI 体验：

```bash
python -m pytest tests/ui/test_m3_experience.py -v
```

预期 `7 passed`，覆盖自定义难度、最近设置恢复、暂停保护、主题、音效事件、最佳成绩、提示和动画。

常见 DPI：

```bash
python -m pytest tests/test_dpi.py -v
```

预期 `4 passed`，每项在隔离子进程中使用 100%、125%、150%、200% 缩放创建并切换三种经典棋盘。

## 11. M3 人工测试清单

### 自定义难度与持久化

1. 从“游戏 → 自定义”打开对话框；
2. 检查行数范围 9～24、列数范围 9～30，雷数上限随尺寸变化；
3. 选择一个自定义棋盘并开始游戏；
4. 切换深色主题，关闭后重新启动；
5. 确认自定义难度、主题和音效开关均恢复。

### 暂停

1. 左键翻开任意格，使计时开始；
2. 按 `P` 或选择“游戏 → 暂停”；
3. 确认计时停止、棋盘答案完全隐藏，并显示暂停遮罩；
4. 再按 `P`，确认棋盘恢复且计时继续；
5. 确认准备、胜利和失败状态不能进入暂停。

### 主题、音效与成绩

1. 在经典和深色主题间切换，确认数字、旗帜、错误旗帜和爆炸格均清晰；
2. 打开音效，确认翻开、插旗、胜利和失败各有短音效；
3. 关闭音效，确认上述操作静音；
4. 完成一局用时大于 0 秒的游戏，确认胜利提示和短暂高亮动画；
5. 从“游戏 → 最佳成绩”查看初级、中级、高级记录；
6. 用更慢时间完成同难度，确认不会覆盖原记录；用更快时间完成则应更新。

### Windows 显示缩放

分别在 Windows 显示设置中选择 100%、125%、150%、200%，每档重新启动程序并检查：

1. 初级、中级、高级和自定义棋盘均完整显示；
2. 菜单、计数器、笑脸、暂停文字没有重叠或裁切；
3. 鼠标点击位置与格子一致；
4. 深色和经典主题文字清晰。

## 12. 用户数据与损坏恢复

默认设置文件：

```text
%LOCALAPPDATA%\ClassicMinesweeper\settings.json
```

验证损坏恢复前先关闭游戏并备份该文件，然后把内容改为不完整 JSON 后重启。预期程序不崩溃，并恢复初级、经典主题和启用音效的默认设置。测试后可恢复备份。

自动化或临时运行可设置 `MINESWEEPER_DATA_DIR` 指向测试目录，避免读写真实用户数据。

## 13. M5 AI 测试

```bash
python -m pytest tests/ai tests/ui/test_agent_mode.py -v
```

预期 `45 passed`，覆盖 AI 接口不含种子与雷位、动作合法性校验、随机 AI 必达终局、启动/暂停/继续/单步/停止、调速、非法动作拒绝与记录、异常与超时、工作线程结果回到主线程，以及观看模式不影响玩家成绩。

### 人工验证

1. 选择“AI → 观看 AI”，确认棋盘下方出现控制面板且没有裁切；
2. 点击“单步”，确认只执行一步，并显示步数与坐标；
3. 点击“继续”，拖动速度滑块，确认播放速度立即变化，窗口可正常拖动；
4. 按 `P` 暂停再继续，确认棋盘保持不变且计时同步停止/恢复；
5. 观看期间点击棋盘，确认没有反应；
6. 一局结束后点击“再来一局”，确认自动开始新局；
7. 在深色主题和高级难度下重复检查面板显示；
8. 再次选择“观看 AI”退出，确认面板消失、窗口恢复原尺寸，且最佳成绩未变化。
