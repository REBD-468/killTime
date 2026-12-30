# 项目执行日志

> 本文档是项目所有实际操作的统一流水记录。项目规则见 [PROJECT_RULES.md](PROJECT_RULES.md)，开发进度见 [DEVELOPMENT_TODOS.md](DEVELOPMENT_TODOS.md)。

## 记录规范

每次执行操作后，在当天日期下追加记录，至少包括：

- 时间或执行顺序；
- 执行内容；
- 使用的关键命令或修改的文件；
- 执行结果；
- 验证方式；
- 遇到的问题、处理方式以及未完成事项。

禁止修改历史记录来掩盖失败或改变事实。发现旧记录错误时，应追加更正说明。

---

## 2026-08-03

### 001：检查现有 Python 开发环境

- **执行内容：** 检查当前工作目录、Python 解释器、Conda、pip 及初始开发依赖。
- **工作目录：** `D:\projects\killTime`
- **结果：**
  - 项目目录为空，尚无 Python 项目文件；
  - 当前默认解释器为 `D:\anaconda3\python.exe`；
  - 默认 Python 版本为 3.12.4，64 位；
  - 当前处于 Conda `base` 环境，不是项目独立环境；
  - pip 版本为 24.0；
  - `pip check` 未发现损坏依赖；
  - `base` 中已有 pytest 7.4.4 和 mypy 1.10.0；
  - `base` 中未安装 PySide6、Ruff 和 PyInstaller；
  - Tkinter 8.6 可用。
- **额外检查：** 检查已有 `my_new_env` 环境。
- **额外结果：**
  - Python 3.13.11；
  - 环境路径为 `D:\anaconda3\envs\my_new_env`；
  - 未安装 PySide6、pytest、Ruff、mypy 和 PyInstaller；
  - pip 依赖检查正常。
- **异常记录：** 使用 `conda run -n my_new_env python -c` 执行包含换行的脚本时，Conda 报告不支持参数内换行；随后改用环境内 Python 绝对路径完成检查。
- **文件修改：** 无。

### 002：创建扫雷项目独立环境

- **执行内容：** 创建名为 `minesweeper` 的 Conda 独立环境。
- **关键命令：** `conda create -n minesweeper python=3.12 pip -y`
- **结果：** 创建成功。
- **环境信息：**
  - 环境名称：`minesweeper`；
  - Python：3.12.13；
  - 架构：64 位；
  - 环境路径：`D:\anaconda3\envs\minesweeper`；
  - Python 路径：`D:\anaconda3\envs\minesweeper\python.exe`；
  - pip：26.2。
- **验证：**
  - `conda info --envs` 可看到 `minesweeper`；
  - 环境内 Python 和 pip 可以运行；
  - `pip check` 显示 `No broken requirements found`。
- **文件修改：** 无。

### 003：安装项目开发依赖

- **执行内容：** 在 `minesweeper` 环境中安装 GUI、测试、覆盖率、代码检查、类型检查和打包工具。
- **关键命令：** `conda run -n minesweeper python -m pip install PySide6 pytest pytest-cov ruff mypy pyinstaller`
- **安装结果：**
  - PySide6 6.11.1；
  - Qt 6.11.1；
  - pytest 9.1.1；
  - pytest-cov 7.1.0；
  - Ruff 0.16.1；
  - mypy 2.3.0；
  - PyInstaller 6.21.0。
- **验证：**
  - 成功导入 PySide6；
  - 成功创建 `QApplication` 实例；
  - pytest、Ruff、mypy、PyInstaller 版本命令均正常；
  - `pip check` 未发现依赖问题。
- **文件修改：** 无。

### 004：建立项目文档与过程规则

- **执行内容：** 将扫雷开发计划拆分为里程碑 TODO，并建立统一执行日志和项目规则。
- **新增文件：**
  - [DEVELOPMENT_TODOS.md](DEVELOPMENT_TODOS.md)：M0～M9 的开发任务、验收标准、总体进度和需求变更记录；
  - [EXECUTION_LOG.md](EXECUTION_LOG.md)：统一记录项目实际执行过程；
  - [PROJECT_RULES.md](PROJECT_RULES.md)：规定执行日志和文档同步要求；
  - [CLAUDE.md](CLAUDE.md)：将文档维护要求固化为项目级开发约束，确保后续会话持续遵守。
- **补录内容：** 将本次会话已经完成的环境检查、Conda 环境创建和依赖安装补录到日志。
- **验证：**
  - 确认 M0～M9 共十个里程碑均已写入 TODO 文档；
  - 确认两条用户指定规则均已写入规则文档和需求变更记录；
  - 确认四份项目 Markdown 文档均已创建；
  - 检查文档之间的职责和相互链接保持一致。
- **结果：** 项目文档体系建立完成。
- **后续要求：** 从下一次操作开始，代码、配置、命令、测试、失败与需求变化均应按规则同步到上述文档。

### 005：开始执行 M0 与 M1

- **新增需求：** 完成 M0 并自测；只有 M0 自测全部通过后才能执行 M1；M1 完成后提供可复现的测试方法。
- **影响范围：** M0 项目初始化、M1 纯逻辑核心、测试与使用文档。
- **执行顺序：** M0 实现 → M0 完整自测门禁 → M1 实现与测试 → M1 完整质量门禁 → 文档同步。
- **约束：** M0 任一门禁失败时先记录并修复，不提前进入 M1。
- **当前状态：** 开始执行 M0 剩余任务。

### 006：完成 M0 项目初始化并通过自测

- **执行内容：** 创建标准 `src` 项目骨架、项目配置、最小 PySide6 应用、GUI 冒烟测试、README 和忽略规则。
- **新增文件：** `pyproject.toml`、`.gitignore`、`README.md`、`src/minesweeper/__init__.py`、`src/minesweeper/__main__.py`、`src/minesweeper/main.py`、`src/minesweeper/ui/__init__.py`、`src/minesweeper/ui/main_window.py`、`tests/test_app.py`。
- **关键设计：** 使用 setuptools `src` 布局；`create_application()` 可创建或复用 QApplication，便于测试；GUI 测试采用 Qt offscreen 平台。
- **执行命令：** 可编辑安装、pytest、Ruff 检查、Ruff 格式检查、mypy 严格检查及 GUI 启动链路测试。
- **验证结果：**
  - 可编辑安装成功；
  - pytest：1 passed；
  - Ruff lint：All checks passed；
  - Ruff format：11 files already formatted；
  - mypy：Success，5 个源文件无问题；
  - GUI smoke test：成功创建、显示并关闭真实 MainWindow。
- **异常：** 无。
- **结论：** M0 全部 TODO 与验收标准已满足，可以按需求进入 M1。

### 007：M1 首轮核心测试发现测试局面问题

- **执行内容：** 运行 `python -m pytest tests/core --cov=minesweeper.core --cov-report=term-missing --cov-fail-under=90`。
- **结果：** 38 项测试中 37 通过、1 失败；核心覆盖率 97.64%，已超过 90% 门槛。
- **失败项：** `test_chord_rejects_unrevealed_and_zero_cells` 预期 `cell_has_no_adjacent_mines`，实际得到 `game_finished`。
- **原因：** 测试在 3×3 单雷局面翻开零格后，BFS 已自动翻开所有安全格并赢得游戏；后续 chord 被终局门禁正确拒绝。失败来自测试夹具场景设计，而非核心规则错误。
- **处理：** 调整测试局面，用旗帜阻止一个安全格被洪泛展开，使游戏保持进行中后再验证零格 chord 拒绝原因。
- **后续：** 修正后重新运行核心测试与完整质量门禁。

### 008：M1 第二轮门禁发现格式问题

- **执行结果：** 核心测试 38 passed，核心覆盖率 98.23%；全量测试 39 passed。
- **失败阶段：** Ruff 检查未通过，因此后续格式、mypy 与 pip check 未在该串联命令中执行。
- **问题：** `core/game.py` 有一行超过 100 字符；`test_architecture.py` 的导入顺序不符合 Ruff 规则。
- **处理：** 手工拆分长行并整理导入顺序，随后重新运行完整门禁。
- **补充复查：** 首次手工调整仍未符合 Ruff 对标准库导入块的格式要求；单文件复查及第二次完整门禁都仍报 1 个 `I001`。读取文件后确认导入顺序正确，问题是导入块后的空行数量。改用 Ruff 自动修复该唯一格式问题，再执行完整门禁。

### 009：M1 第三轮门禁发现代码尚未格式化

- **执行结果：** 核心测试 38 passed、覆盖率 98.23%；全量测试 39 passed；Ruff lint 通过。
- **失败阶段：** `ruff format --check .` 报告 `core/game.py` 和 `tests/core/conftest.py` 需要格式化，因此 mypy 与 pip check 未在串联命令中执行。
- **处理：** 执行 Ruff formatter 格式化项目，再重新运行完整门禁。

### 010：完成 M1 纯逻辑核心并通过最终门禁

- **执行内容：** 完成纯 Python 扫雷核心、全面单元测试、公开状态边界和测试说明文档。
- **核心文件：** `src/minesweeper/core/models.py`、`difficulty.py`、`game.py`、`__init__.py`。
- **实现内容：**
  - 格子、游戏、动作、动作结果、难度与公开状态模型；
  - 任意合法棋盘、固定种子、首次点击延迟布雷；
  - 空间足够时保护首击九宫格，高密度小棋盘至少保护首击格；
  - 邻雷数、单格翻开、BFS 空白展开、插旗/取消；
  - chord 快速展开、错误旗帜触雷、胜负判断和终局锁定；
  - 所有状态变化通过 `apply_action()`；
  - 不含隐藏答案的不可变 `PublicGameState`。
- **测试文件：** `tests/core/` 下难度、生成、动作、胜负、公开状态和架构测试，共 38 项。
- **最终门禁结果：**
  - 核心测试：38 passed；
  - 核心分支覆盖率：98.82%，高于 90% 要求；
  - 全量测试（含 GUI 冒烟）：39 passed；
  - Ruff lint：All checks passed；
  - Ruff format：22 files already formatted；
  - mypy strict：9 个源文件无问题；
  - pip check：No broken requirements found。
- **额外校正：** 调整 `no_hidden_neighbors` 测试局面，使测试实际命中对应 chord 拒绝分支；最终覆盖率由 98.23% 提升至 98.82%。
- **文档：** 新增 `TESTING.md`，并在 README 中加入测试文档链接；同步完成 M0/M1 TODO、完成度、需求状态和下一步。
- **测试文档复核：** 实际执行 `TESTING.md` 中的核心手工调用命令，输出 `True GameStatus.ACTIVE 46 10`，动作接受、状态和剩余雷数符合文档预期。
- **结论：** M0 与 M1 均已完成、自测通过，未实现 M2 完整可点击棋盘。

### 011：开始执行 M2 经典扫雷界面

- **新增需求：** 完成 M2 全部经典扫雷 GUI 功能，完成后提供自动和人工测试方法。
- **影响范围：** 终局公开状态、棋盘控件、主窗口、计时器、难度菜单、UI 自动化测试和测试文档。
- **范围约束：** 只实现 M2，不提前实现 M3 的自定义难度、成绩、主题、暂停、音效或持久化。
- **当前状态：** M2 标记为进行中，开始扩展终局显示所需的安全公开状态。

### 012：M2 首轮 UI 测试导入失败

- **执行内容：** 运行 `python -m pytest tests/ui tests/test_app.py -v`。
- **结果：** 收集到 5 项测试，2 个测试模块在收集阶段失败。
- **原因：** `QShortcut` 被错误地从 `PySide6.QtWidgets` 导入；在 PySide6 中它属于 `PySide6.QtGui`。
- **处理：** 修正导入位置后重新执行 UI 测试。
- **复测结果：** 12 项中 11 通过、1 失败；重开测试使用 `CellButton` 类型查找普通 `QPushButton`，因此找不到 `resetButton`。实现本身正常，测试查询类型错误。
- **复测处理：** 改为按 `QPushButton` 类型和 objectName 查找，然后再次运行 UI 测试。
- **第三轮结果：** 12 项中仍有 1 项失败；笑脸重开通过，但 F2 后雷数仍为 009。
- **原因：** 菜单 QAction 和独立 QShortcut 同时注册 F2，形成快捷键歧义，Qt 未触发重开。
- **处理：** 保留窗口级 QShortcut 作为唯一 F2 处理器，菜单文字直接显示 F2 提示但不重复注册快捷键。
- **第四轮结果：** F2 在 offscreen 自动化环境中仍未触发 QShortcut，其他 11 项通过。
- **进一步处理：** 改为在主窗口 `keyPressEvent()` 中直接处理 F2；这既消除快捷键上下文差异，也能由真实键盘事件稳定测试。
- **UI 最终复测：** 12 passed。

### 013：M2 首轮完整门禁发现静态检查问题

- **测试结果：** 核心测试 39 passed，核心覆盖率 98.83%；全量测试 51 passed。
- **失败阶段：** Ruff lint 报告 `BoardWidget.NUMBER_COLORS` 是未声明 ClassVar 的可变类属性，因此后续格式、mypy 和 pip check 未在串联命令中执行。
- **处理：** 将数字颜色映射标注为 `ClassVar[dict[int, str]]`，再重新执行完整门禁。
- **第二轮门禁：** 核心 39 passed、覆盖率 98.83%，全量 51 passed，Ruff lint 通过；Ruff format 报告 2 个文件需要格式化，导致 mypy 与 pip check 未执行。
- **第二轮处理：** 执行 Ruff formatter 后再次运行完整门禁。
- **第三轮门禁：** 核心 39 passed、覆盖率 98.83%，全量 51 passed，Ruff lint 和 format 均通过；mypy 报告 `BoardWidget.render` 与 QWidget 自带 `render` 方法签名冲突，pip check 未执行。
- **第三轮处理：** 将业务方法重命名为 `render_state`，避免意外覆盖 Qt API，并同步所有调用与测试。

### 014：真实 GUI 首轮交互脚本失败

- **执行内容：** 启动真实 Qt 主窗口并自动执行右键插旗、笑脸重开、菜单难度切换、首次翻开和截图。
- **结果：** 右键与笑脸步骤成功，难度菜单脚本在重复通过临时 `QMenu` 包装对象获取动作时发生 `Internal C++ object already deleted`。
- **判断：** 这是验证脚本持有临时 PySide `QMenu` 包装对象的生命周期问题；自动化 UI 测试中的窗口和难度切换已通过，不是游戏菜单实现崩溃。
- **处理：** 改为通过窗口持有的难度 QAction 触发菜单动作，避免临时包装对象，然后重跑真实 GUI 验证并检查截图。

### 015：完成 M2 并通过最终验证

- **主要实现：**
  - 新增 `CellButton`，支持左键、右键和左键双击信号；
  - 新增 `BoardWidget`，渲染经典立体格、彩色数字、旗帜、地雷、爆炸格和错误旗帜；
  - 重构 `MainWindow`，加入顶部雷数、笑脸、计时器、F2、重开和三种经典难度菜单；
  - UI 所有操作均通过核心 `apply_action()`，显示来自公开状态；
  - 公开状态仅在失败终局提供地雷真值，游戏进行中和胜利时仍不泄露答案。
- **自动测试：**
  - UI 专项：13 passed；
  - 核心：39 passed；
  - 全量：52 passed；
  - 核心覆盖率：98.83%；
  - 三种经典难度均通过真实 UI 事件完成整局获胜测试。
- **质量检查：** Ruff lint 通过；Ruff format 29 个文件均已格式化；mypy strict 检查 11 个源文件无问题；pip check 无损坏依赖。
- **真实应用验证：** 成功启动实际 Qt 窗口，并通过真实鼠标事件验证右键插旗、笑脸重开、菜单切换初级/中级、首次左键翻开和空白区展开；成功保存并目视检查截图。
- **截图检查：** 经典灰色立体棋盘、`010` 雷数、`000` 计时、笑脸按钮、彩色数字、隐藏格与展开区域均显示正确，窗口有实际内容且响应正常。
- **文档：** 更新 `README.md` 为可玩单机状态；重写 `TESTING.md`，增加 M2 自动测试命令和完整人工测试清单；同步 M2 全部 TODO、验收标准、需求状态和下一步。
- **遗留范围：** M3 的自定义难度、成绩、暂停、音效、主题和高 DPI 专项优化尚未实现，符合本轮范围约束。
- **结论：** M2 已完成并通过自动、静态和真实 GUI 验证。

## 2026-08-07

### 016：开始执行 M3 并预检独立环境

- **新增需求：** 开始执行 M3 游戏体验完善。
- **影响范围：** 设置和成绩持久化、自定义难度、暂停、音效、主题、终局提示、胜利动画、高 DPI、自动测试与使用文档。
- **环境策略：** 后续命令直接使用 `D:\anaconda3\envs\minesweeper\python.exe`，避免当前终端是否激活 Conda 环境影响结果；不修改用户的 Conda 或 VS Code 全局配置。
- **预检命令：** 检查独立环境中的 Python、PySide6、项目版本及 `pip check`。
- **预检结果：** Python 3.12.13、PySide6 6.11.1、项目版本 0.1.0；解释器为 `D:\anaconda3\envs\minesweeper\python.exe`；`pip check` 显示 `No broken requirements found`。
- **进度同步：** 已将 M3 标记为进行中，并记录本次需求变更和下一步。
- **异常：** 无。
- **当前状态：** 开始实现 M3 持久化层。

### 017：完成 M3 持久化层首轮实现与专项测试

- **新增文件：** `src/minesweeper/persistence/models.py`、`repository.py`、`__init__.py`、`tests/persistence/test_repository.py`。
- **实现内容：** 不可变设置模型、经典/自定义难度稳定键、按难度最佳成绩、Windows 用户数据目录、环境变量测试覆盖、带版本号 JSON、逐字段校验、损坏数据回退、迁移入口和临时文件加 `os.replace()` 原子写入。
- **架构边界：** `AppRepository` Protocol 为后续 SQLite 成绩仓储预留可替换接口；UI 测试可以注入临时仓储，不读写真实用户数据。
- **测试命令：** `D:/anaconda3/envs/minesweeper/python.exe -m pytest tests/persistence -v`。
- **结果：** 7 passed。
- **异常：** 无。
- **后续：** 将持久化层接入自定义难度、最近难度、主题、音效和最佳成绩界面。

### 018：完成 M3 体验功能首轮集成和专项测试

- **主要实现：**
  - 新增自定义难度对话框，限制 9～24 行、9～30 列、10～668 雷，并按棋盘容量动态修正雷数上限；
  - 主窗口恢复并保存最近难度、主题和音效设置；
  - 增加 P 键/菜单暂停，暂停时停止计时、显示遮罩并在动作入口拒绝操作；
  - 新增集中式经典/深色主题，棋盘可按最近公开状态原地重绘；
  - 配置 Qt High-DPI 缩放舍入策略；
  - 新增可注入非阻塞音效服务及 reveal、flag、win、loss 四个短 WAV 包资源；
  - 增加按难度最佳成绩、新纪录判断、非阻塞胜负提示和有限次数胜利高亮动画。
- **配置变更：** `pyproject.toml` 声明 WAV package data；测试全局使用临时应用数据目录，不污染真实 Windows 用户数据。
- **新增测试：** `tests/ui/test_m3_experience.py`、`tests/test_dpi.py`；覆盖自定义难度、设置恢复、暂停保护、主题、音效、成绩、提示、动画和 1.0/1.25/1.5/2.0 四档缩放。
- **专项命令：** `D:/anaconda3/envs/minesweeper/python.exe -m pytest tests/persistence tests/ui tests/test_app.py tests/test_dpi.py -v`。
- **结果：** 31 passed；四档 DPI 隔离子进程测试全部通过，原有 M2 UI 回归全部通过。
- **异常：** 无。
- **后续：** 执行 Ruff、mypy 和全量质量门禁，发现问题后如实记录并修复。

### 019：M3 首轮静态门禁发现规范与格式问题

- **执行内容：** 并行运行 Ruff lint、Ruff format check 和 mypy strict。
- **结果：** mypy strict 通过（19 个源文件无问题）；Ruff lint 失败，共 20 项；format check 报 2 个文件需要格式化。
- **主要问题：** 持久化记录校验可合并嵌套条件；中文 UI 文案中的全角标点触发 RUF001；自定义对话框有未使用的属性表达式；主窗口有未使用导入和长行；测试辅助函数使用实例作为默认参数；两个文件尚未按 Ruff 格式化。
- **判断：** 均为静态规范和格式问题，专项功能测试此前已全部通过。
- **处理计划：** 调整实现和测试文案/签名后执行 Ruff formatter，再重新运行专项及完整门禁。

### 020：修复静态门禁并完成首轮完整质量门禁

- **修复内容：** 合并持久化校验条件；调整全角歧义标点；移除未使用导入；修正测试默认参数；由 Ruff formatter 格式化 2 个文件。
- **专项复测：** M3 持久化、UI、应用及 DPI 共 31 passed；Ruff lint 通过。
- **完整门禁结果：** 核心 39 passed，核心覆盖率 98.83%；全量 70 passed；Ruff lint 通过；Ruff format 41 个文件均已格式化；mypy strict 检查 19 个源文件无问题；`pip check` 无损坏依赖。
- **异常：** 无。

### 021：真实 Windows GUI 交互和截图验证

- **执行方式：** 使用独立 `minesweeper` Python、Qt Windows 平台和临时 `MINESWEEPER_DATA_DIR` 启动实际窗口，不修改真实用户设置。
- **实际交互：** 显示窗口和菜单；切换深色主题；真实左键开始游戏；暂停并显示遮罩；继续；切换到 12×18、35 雷自定义棋盘；关闭后重新创建窗口验证主题与难度持久化。
- **结果：** 全部断言通过；暂停窗口 276×353，自定义窗口 528×437；菜单、计数器、暂停文字和棋盘均无裁切。
- **截图检查：** 深色暂停遮罩内容清晰，棋盘答案完全隐藏；12×18 深色自定义棋盘布局完整，35 雷计数正确，立体边框和状态区显示正常。
- **数据隔离：** 设置仅写入系统临时目录中的 `settings.json`。
- **补充审查：** 发现持久化读取虽然经过核心 `Difficulty` 校验，但可接受 M3 UI 范围外的自定义尺寸或伪造经典名称。已增加恢复边界：经典名称必须精确匹配经典参数，自定义必须符合 9～24 行、9～30 列、10～668 雷和容量上限，否则回退初级；新增专项测试后持久化测试 8 passed，Ruff 和 mypy 均通过。
- **音效说明：** 音效事件、开关和 WAV 加载由自动测试验证；当前自动化无法客观判断扬声器实际听感，人工听感检查留在测试清单中。

### 022：完成 M3 最终门禁和文档同步

- **最终门禁：** 全量 71 passed；Ruff lint 通过；Ruff format 41 个文件均已格式化；mypy strict 检查 19 个源文件无问题；`pip check` 无损坏依赖。
- **文档：** 更新 `README.md`，说明 M3 功能和默认用户数据目录；扩展 `TESTING.md`，加入持久化、体验、DPI、音效、成绩和损坏恢复测试方法；将 `DEVELOPMENT_TODOS.md` 中 M3 的 23 项 TODO 与验收标准全部标记完成。
- **进度：** M3 已完成，100%（23/23）；需求变更状态改为已完成，下一步更新为 M4 AI 接口与运行环境。
- **文档复核：** 测试总数、命令预期、M3 任务数量、执行日志和总体进度已校正并保持一致。
- **遗留验证：** 真实扬声器听感需用户按人工测试清单确认；音效代码路径、开关行为和资源加载已通过自动验证，不影响 M3 功能完成判定。
- **结论：** M3 实现、必要验证和文档同步均已完成。

---

## 2026-08-08

### 023：规划 C/S 多人竞技并确认四项架构决策

- **新需求：** 在 M3 与原 AI 里程碑之间插入 C/S 多人竞技任务；S 端可控制、观察多人竞技并向 C 端提供排名。本轮先列计划，不实施产品代码。
- **需求确认结果：** 首版采用同种子、统一安全起点、每人独立棋盘竞速；用户名密码身份；Web 管理台；多台电脑连接同一 Wi-Fi 的局域网单服务器。
- **架构结论：** 采用服务器权威模型，C 端只提交动作；服务器持有每位玩家的 `MinesweeperGame`，统一计算时间、状态、进度、结果和排名，不信任客户端上报的成绩、种子或棋盘。
- **里程碑建议：** 插入新 M4“C/S 多人竞技平台”，原 M4～M9 顺延为 M5～M10。由于用户要求仅规划，本次没有修改产品依赖、源代码或正式里程碑编号。
- **结果：** 详细实施计划已形成，涵盖 FastAPI/Uvicorn、REST/WebSocket、SQLite WAL、账号安全、比赛状态机、实时名次、Elo、Web 管理台、PySide6 在线客户端、自动测试与局域网人工验收。

### 024：创建 M4 沟通与架构决策演示文稿

- **新需求：** 将与 Claude 讨论 M4 的过程制作成详细中文 PPT，重点展示竞技规则、身份体系、S 端形态和部署环境四个确认问题；同时提供可供新会话快速实施和测试的极小 C/S Demo 简报。
- **创建规范：** 启用 PPTX 创建流程，完整读取 `html2pptx.md`；采用 16:9“技术决策档案”风格，深炭黑背景、红色决策强调、青绿色网络与选中状态。
- **环境检查：** Node.js v24.14.0 和 Python 3.12.4 可用；系统没有 `soffice`/LibreOffice；未发现 PowerPoint 可执行文件。
- **工作目录：** 创建 `artifacts/m4-presentation/slides/` 和 `artifacts/m4-presentation/rendered/`。
- **依赖操作：** 在演示产物目录通过 `npm install --no-save --prefix artifacts/m4-presentation pptxgenjs playwright sharp` 安装本地生成依赖。该操作不修改扫雷产品依赖或 `pyproject.toml`。
- **失败与修复：**
  - 首次运行缺少 `pptxgenjs`；安装本地 Node 依赖后解决；
  - `LAYOUT_16X9` 在当前 PptxGenJS 版本中无效；改为自定义 10×5.625 英寸布局；
  - Playwright 浏览器下载在 30% 后超时并由后台任务终止；没有将其视为成功，改用本机 Chrome 可执行文件；
  - 标准 `thumbnail.py` 因环境缺少 Pillow 而失败；未安装或声称使用 LibreOffice；
  - `python -m markitdown` 因未安装模块失败，未用于内容验证。
- **生成结果：** 使用 `html2pptx` 将 18 页 HTML 转换为 `artifacts/m4-presentation/Windows扫雷M4-CS多人竞技沟通与架构决策.pptx`，包括项目背景、原 M4 澄清、四个确认问题、决策收敛、服务器权威架构、状态与排名、里程碑变化、范围边界和极小 Demo。
- **验证结果：**
  - 使用本机 Chrome 将全部 18 页 HTML 渲染为 PNG；
  - 使用 Sharp 生成 `contact-sheet.png` 并进行人工视觉检查，未发现文本裁切、重叠、越界或明显低对比度；
  - PPTX 作为 ZIP 可正常读取，18 个 slide XML 均可解析，文件大小 503248 字节；
  - 由于缺少 LibreOffice/Pillow/PowerPoint，没有完成独立 Office 渲染链验证，此限制如实保留。

### 025：创建极小 C/S Demo 新会话实施简报并同步文档

- **产物：** 创建 `artifacts/CS_MINI_DEMO_SESSION_PROMPT.md`，可直接粘贴到新 Claude Code 会话。
- **Demo 范围：** Python 3.12 标准库、asyncio TCP、JSON Lines、一个权威计数器、多个命令行客户端、服务器暂停/继续/重置、实时简单排名、请求 ID 幂等。
- **测试要求：** 简报规定至少 10 类 pytest 自动测试，以及服务器与两个真实客户端的加入、计数、排名、暂停拒绝、继续、断开和关闭人工演示。
- **范围控制：** 明确不实现扫雷棋盘、数据库、TLS、真实账号、GUI、Elo、复杂重连或完整 M4，避免把展示 Demo 误当生产系统。
- **文档同步：** 在 `DEVELOPMENT_TODOS.md` 需求变更记录中加入 C/S 规划和 PPT/Demo 交付；说明 C/S 产品尚未实施，正式里程碑编号暂不重排。
- **结论：** PPT、Demo 新会话简报、视觉检查和项目过程文档均已同步；没有修改扫雷产品代码或把 C/S M4 标记为已开始。

---

## 2026-11-12

### 026：验证现有单机版并确认 C/S 实施

- **新需求：** 用户要求“先 3 后 1”，即先验证现有单机版与测试，再开始实施 C/S 多人竞技。
- **执行内容：** 使用 `D:\anaconda3\envs\minesweeper\python.exe` 运行完整质量门禁。
- **结果：**
  - 全量 pytest：71 passed；
  - Ruff lint：All checks passed；
  - Ruff format：44 files already formatted；
  - mypy strict：19 个源文件无问题；
  - `pip check`：No broken requirements found。
- **结论：** M0～M3 单机版稳定可用，确认进入 C/S 实施。

### 027：正式插入 M4 并重排里程碑

- **执行内容：** 按 2026-08-08 规划，将 C/S 多人竞技正式插入为新 M4，原 M4～M9 顺延为 M5～M10。
- **文件修改：** `DEVELOPMENT_TODOS.md`（里程碑表、M4 新章节含 Phase 1/2/3 与验收标准、M5～M10 标题重排、需求变更记录、下一步）。
- **结果：** 里程碑编号重排完成，M4 标记为进行中。

### 028：实现 M4 Phase 1 服务器权威后端

- **新增依赖：** 在 `minesweeper` 环境安装 `fastapi`、`uvicorn[standard]`、`httpx`；在 `pyproject.toml` 新增 `server` 可选依赖组、补充 `dev` 组并新增 `minesweeper-server` 控制台脚本。安装仅限扫雷环境，未改动用户全局 Conda。
- **新增文件：**
  - `src/minesweeper/server/__init__.py`；
  - `accounts.py`：线程安全内存账号库，PBKDF2-HMAC-SHA256 密码哈希，令牌签发与校验，用户名/密码校验；
  - `matches.py`：`MatchManager`/`Match`/`PlayerSession`，每位玩家独立 `MinesweeperGame`，同种子+固定安全起点开局保证公平可复现，权威计时、进度与名次，终局锁定，房主开始/重置；
  - `schemas.py`：pydantic 请求/响应模型与序列化（公开棋盘不泄露地雷）；
  - `app.py`：FastAPI 应用工厂，REST（注册/登录/建赛/列表/加入/开始/重置/棋盘/动作）+ WebSocket 房间广播，Bearer 令牌鉴权；
  - `run.py`：uvicorn 命令行启动器。
- **设计要点：** 服务器权威模型——动作模型只含 `action/row/column`，不含成绩字段，客户端无法伪造成绩或排名；所有状态变化经核心 `apply_action()`。
- **失败与修复：** FastAPI 端点因 `from __future__ import annotations` 将注解字符串化，导致依赖别名 `CurrentUser` 无法在模块全局解析，`user` 被误判为必填查询参数（422）；移除 `app.py` 的该 future 导入后修复（Python 3.12 原生支持所需注解）。

### 029：M4 Phase 1 测试与质量门禁

- **新增测试：** `tests/server/`——`test_accounts.py`（8）、`test_matches.py`（10）、`test_api.py`（11，含 WebSocket 广播与非法令牌、伪造成绩拒绝），conftest 提供确定性时钟、固定种子与 `find_mines` 探测助手。
- **专项结果：** 服务器测试 29 passed。
- **静态修复：** 新增文件中的全角歧义标点（`～，：（）`）触发 RUF001，按既有项目约定改写为无歧义中文；移除未启用规则的 `noqa`（RUF100）。
- **完整门禁：**
  - 全量 pytest：100 passed（71 既有 + 29 服务器）；
  - Ruff lint：All checks passed；
  - Ruff format：55 files already formatted；
  - mypy strict：25 个源文件无问题；
  - `pip check`：No broken requirements found。

### 030：真实服务器运行验证

- **执行方式：** 后台启动 `python -m minesweeper.server.run --host 127.0.0.1 --port 8771`，用 httpx 客户端跑完整流程后关闭进程。
- **验证结果：** 注册（201）、登录签发令牌、建赛、第二名玩家加入（player_count=2）、无令牌访问被拒（401）、房主开始（running）、读取棋盘（active，首翻级联显示 19 格）、提交动作、读取权威排名均正常；两名玩家同种子同起点棋盘进度一致（均 0.9）。
- **权威校验佐证：** 对 5×5、4 雷、中心起点，`(0,0)` 已被级联翻开，再次翻开被正确拒绝（accepted=False，状态保持 active），证明服务器以核心引擎校验动作而非信任客户端。
- **结论：** M4 Phase 1 实现、自动测试、静态门禁与真实运行验证均完成；文档已同步。Phase 2（Web 管理台）与 Phase 3（PySide6 在线客户端）待后续启动。

### 031：实现 M4 Phase 2 Web 管理台

- **新增文件：** `src/minesweeper/server/web/__init__.py`、`src/minesweeper/server/web/console.html`（自包含单页：原生 JS，无构建步骤）。
- **功能：** 账号注册/登录、创建比赛、刷新比赛列表、选中比赛后经 WebSocket 订阅实时排名（进度条、状态、用时），管理员开始/重置；深炭黑背景、青绿强调，呼应 M4 PPT 风格。
- **服务接入：** `app.py` 在 `/` 以 `HTMLResponse` 提供控制台，页面经 `importlib.resources` 从包数据读取；`pyproject.toml` 新增 `minesweeper.server.web = ["*.html"]` 包数据，确保安装后随包分发。
- **设计说明：** 控制台页面本身公开，其调用的 API 仍强制令牌鉴权；WebSocket 用登录令牌作查询参数订阅。
- **新增测试：** `tests/server/test_web.py`——页面返回 200 且为 text/html、包含标题与脚本依赖的关键元素/WS 路径；验证页面公开而 `/api/matches` 仍需鉴权（401）。

### 032：M4 Phase 2 测试、门禁与真实验证

- **完整门禁：**
  - 全量 pytest：102 passed（新增 2 项 Web）；
  - Ruff lint：All checks passed；
  - Ruff format：57 files already formatted；
  - mypy strict：26 个源文件无问题；
  - `pip check`：No broken requirements found。
- **真实服务器验证：** 后台启动 `minesweeper.server.run`，确认真实服务器在 `/` 返回 HTML（含标题）；以 `websockets` 客户端订阅管理台所用 WS，依次观察到 lobby 初始快照、start 后 running 广播、bob 翻开 `(0,0)` 后的动作广播，权威排名实时更新（bob 0.86 居首、admin 0.67 其次）。管理台依赖的页面服务与实时广播路径全部打通。
- **浏览器驱动说明：** 本环境未安装 Playwright Python，且此前记录显示浏览器下载会超时；未引入该重型依赖。页面渲染为简单 DOM，其依赖的后端路径已通过真实服务器 API/WS 验证，浏览器交互步骤留在 `TESTING.md` 人工清单中。
- **结论：** M4 Phase 2 实现、自动测试、静态门禁与真实运行验证均完成，文档已同步。Phase 3（PySide6 在线客户端）待启动。

### 033：实现 M4 Phase 3 PySide6 在线客户端

- **新增文件：**
  - `src/minesweeper/client/__init__.py`（仅导出无 Qt 依赖的部分，便于服务端环境引用）；
  - `arena_client.py`：线程安全同步 HTTP 客户端（httpx），注册/登录/建赛/列表/加入/开始/重置/棋盘/动作、WebSocket URL 构造，以及把服务器棋盘 JSON 重建为核心 `PublicGameState` 的 `board_to_public_state`；
  - `online_window.py`：PySide6 在线窗口，`QStackedWidget` 三页（登录/大厅/对局），**复用单机 `BoardWidget`** 渲染服务器权威快照；REST 调用走 `QThreadPool` 工作线程不阻塞 UI，实时排名用 `QWebSocket` 订阅广播；
  - `run.py`：在线客户端启动器，新增 `minesweeper-online` 控制台脚本。
- **设计要点：** 客户端只提交动作，棋盘与排名完全以服务器快照为准；动作往返后用响应中的 board + snapshot 原地重绘。
- **测试：** `tests/server/test_arena_client.py`（5 项，经 Starlette `TestClient` 作为 httpx 传输直连 ASGI 应用：完整在线对局至胜利、棋盘往返一致、未登录拒绝、登录失败透传 401、WebSocket URL 带令牌）；`tests/ui/test_online_window.py`（4 项 offscreen：启动停在登录页、快照填充排名表、棋盘字典渲染 `BoardWidget`、非法 JSON 不崩溃）。

### 034：Phase 3 门禁修复与真实端到端验证

- **静态修复：** 客户端字符串中的 `×`/全角 `，`/`：` 触发 RUF001，按约定替换为安全字符；`ruff format` 自动折行消除 E501；mypy strict 补齐 `dict[str, Any]` 泛型参数与 `list_matches` 元素类型、新增 `_as_dict` 收敛 `Any` 返回、`takeAt` 加 `None` 守卫。
- **真实端到端（关键）：** 后台启动真实服务器，offscreen 驱动真实 `OnlineWindow`——GUI 走注册→登录→大厅→创建→加入→进入对局→开始→翻格全流程：登录进入大厅、列表出现 1 个比赛、进入对局页加载 5×5 棋盘、开始后服务器揭示 12 个安全格且排名表出现 alice、`QWebSocket` 连接建立、通过棋盘信号发起的翻格动作经服务器处理（本次随机命中地雷判负，证明服务器权威处理动作并终局），排名显示 alice 57%。
- **修复的真实缺陷：** 首次端到端发现登录后链路中断——`_Call`（持有发射信号的 `QObject`）在工作线程发射前可能被 Python GC 回收导致回调丢失；改为把在途调用保存在 `self._inflight` 集合中并在完成时移除，复测全流程通过。
- **完整门禁：** 全量 pytest **111 passed**；Ruff lint 通过；Ruff format 63 文件已格式化；mypy strict 30 个源文件无问题；`pip check` 无损坏依赖。

### 035：M4 完成与文档同步

- **里程碑：** M4（C/S 多人竞技平台）Phase 1/2/3 全部完成，里程碑表标记已完成（100%）。
- **文档：** 更新 `DEVELOPMENT_TODOS.md`（Phase 3 勾选、里程碑表、需求变更记录、下一步）、`README.md`（在线客户端启动说明）、`TESTING.md`（客户端测试命令与人工联机步骤）。
- **结论：** M4 实现、自动测试（111 项）、静态门禁与真实服务器+真实客户端端到端验证均完成。下一步为 M5（AI 接口与运行环境）。

### 036：修复在线客户端服务器地址输入框未生效

- **背景：** 讨论局域网部署与客户端打包 exe 时，发现登录页“服务器地址”输入框只显示而未接线——`_do_login`/`_do_register` 仍用启动时构造的 `ArenaClient`，双击 exe（不带 `--server`）的玩家无法改连服务器地址。
- **修复：** 新增 `OnlineWindow._ensure_client()`，在注册/登录前读取输入框地址，若与当前不同则重建 `ArenaClient` 指向该地址并关闭旧客户端。
- **测试：** 新增 `test_server_field_repoints_client`，验证改地址后 `client.base_url` 随之更新。
- **门禁：** 全量 pytest 112 passed；Ruff lint 通过；mypy strict 30 个源文件无问题。
- **部署事实核对：** 本机局域网 IPv4 为 `192.168.1.4`；`minesweeper.server.run --host 0.0.0.0` 可对外提供服务，`/` 返回 200。其他电脑浏览器可直接观赛/管理，游玩需 PySide6 在线客户端（当前需 Python 环境，exe 打包属 M10）。

### 037：联机响应模型设计讨论——维持每步权威（不改代码）

- **用户疑问：** 认为“每一步都发服务器不合理，应本地即时更新、定时批量上报”。
- **关键约束澄清：** 客户端只持有公开状态、不含雷位（防看牌），因此无法在本地预判一次翻开的结果；“本地先更新翻开”必须先决定是否让客户端知道整盘雷位。
- **提出的三条路线：** A 客户端本地开局（用种子+核心引擎生成同盘）+ 定时上报动作序列 + 服务器回放校验（手感最佳但客户端可预知雷位）；B 仅插旗本地即时+批量、翻开仍走服务器（不牺牲防作弊）；C 维持现状。
- **事实依据：** 局域网内每步往返约 1～5ms，基本无感；高延迟公网才明显。目标部署为局域网。
- **用户决策：** 选择 **C 维持现状**，不修改联机响应模型。
- **理由与影响：** 守住 2026-08-08 确认的“服务器权威、不信任客户端成绩/棋盘”原则；局域网场景无感知延迟。本条为决策记录，无代码改动。


### 038：检查进度并实现 M5 AI 接口与运行环境（2026-12-25）

- **进度检查：** M0～M4 已完成，按计划下一步为 M5。改动前基线：全量 pytest 112 passed。
- **执行环境：** 源码复制到 Linux 工作区（Python 3.12，Qt offscreen）开发和测试，再写回本项目目录；未在 Windows 实机运行。
- **新增文件：**
  - `src/minesweeper/ai/`：`interface.py`（`GameInfo`、`VisibleCell`、`AgentDecision`、`CancellationToken`、`MinesweeperAgent`）、`random_agent.py`、`validation.py`，不依赖 Qt；
  - `src/minesweeper/ui/agent_controller.py`：`QTimer` 驱动的运行控制器，以及主线程/工作线程两种决策执行器；
  - `src/minesweeper/ui/agent_panel.py`：观看模式控制面板；
  - `tests/ai/test_agents.py`、`tests/ui/test_agent_mode.py`。
- **修改文件：** `src/minesweeper/ui/main_window.py` 增加“AI → 观看 AI”模式。
- **关键决策：**
  - 复用核心层已有的 `PublicGameState`、`PublicCell`、`Action`，不另建重复模型；`GameInfo` 不含种子，防止 AI 重建答案棋盘；
  - 决策附带 `reason`，供 M6 显示推理原因；`action=None` 表示 AI 无法继续；
  - 非法动作会被拒绝、写入日志并保留记录，连续 3 次则终止运行；
  - 超时或暂停后，迟到的决策结果会被丢弃。主线程执行器无法强制中断，只能在返回后判定超时，耗时 AI 应使用工作线程执行器；
  - 观看模式不记录最佳成绩、不弹结果框，并屏蔽玩家鼠标操作。
- **顺带修复：** `#pauseOverlay` 样式末尾多出一个 `}`，导致 Qt 提示 `gamePanel` 样式表解析失败；修正后提示消失。

### 039：M5 测试、门禁与文档同步（2026-12-25）

- **失败记录：** 首次全量测试 1 failed / 156 passed。`test_speed_change_applies_to_the_waiting_turn` 以“等于 2”等待动作数，间隔为 0 时会越过该值；属测试写法问题，改为“不少于 2”后通过。
- **完整门禁：** 全量 pytest 157 passed（新增 45 项）；核心覆盖率 98.83%；Ruff lint、Ruff format、mypy strict（36 个源文件）、`pip check` 均通过。
- **渲染检查：** offscreen 截图确认初级棋盘在经典/深色主题下面板无裁切，退出观看模式后窗口恢复原尺寸。
- **文档：** 更新 `DEVELOPMENT_TODOS.md`、`README.md`、`TESTING.md`，并更正 `TESTING.md` 中过时的测试数量。
- **遗留：** Windows 实机外观与操作尚待按 `TESTING.md` 第 13 节人工确认；改动未提交 Git。下一步为 M6。

### 040：支持 venv 与 Python 3.13，补充多设备同步（2026-12-29）

- **背景：** 用户说明 `desktop-im0qv1d` 不使用 conda。该机安装的是 Python 3.13，而项目限定 `<3.13`，安装会被拒绝；该机上次 pytest 缓存中除 DPI 测试外的测试文件均加载失败，推测原因是项目未安装。
- **Python 版本：** `requires-python` 放宽为 `>=3.12,<3.14`；`README.md`、`TESTING.md` 补充 venv 步骤并保留 conda 方式。Ruff 和 mypy 仍以 3.12 为目标，避免误用 3.13 专有语法。
- **同步现状检查：** 项目只有普通 Git 远程仓库，没有会话同步机制，且 `.gitignore` 忽略了整个 `.claude/`。
- **同步补充：** 参照用户的 lean-trainer 仓库，新增 `.claude/settings.json`（SessionStart 自动 `git pull --ff-only`）、`.claude/commands/resume.md`、`.claude/commands/handoff.md`、`docs/PROGRESS.md`；`.gitignore` 改为只放行共享设置和命令，`.claude/` 下其余内容仍忽略。
- **规则变更：** `CLAUDE.md` 增加“多设备同步”一节，`PROJECT_RULES.md` 文档职责表增加 `docs/PROGRESS.md`。
- **验证（Linux）：** 全新 3.13 venv 无需额外参数即可安装，157 passed，Ruff 与 mypy 通过；3.12 环境 157 passed；hook 命令在真实克隆中拉取成功，在无上游分支时正确给出失败提示；`git status` 确认共享文件可提交、`settings.local.json` 仍被忽略。
- **遗留：** 未在 Windows 实机验证；改动未提交，需推送后其他电脑才能同步。
- **更正：** `.claude/` 下的三个文件因远程工具禁止写入该目录，未能直接写入本机，已打包交给用户手动解压到项目根目录；放入并提交前，自动拉取和 `/resume`、`/handoff` 不可用。

### 041：实现 M6 基础逻辑 AI（2026-12-29）

- **前置确认：** 用户反馈本机运行正常；远程仓库已有提交 `4a33186`（M5、Python 3.13、多设备同步，含 `.claude/`），本轮在其基础上开发。
- **新增文件：** `src/minesweeper/ai/logic_agent.py`（`deduce` 推理函数与 `LogicAgent`）、`tests/ai/test_logic_agent.py`。
- **推理规则：** 数字已找齐雷则其余未知格安全；缺少的雷数等于未知格数则全为雷；反复推理直到没有新结论，已证明的雷无需先插旗即可参与后续推理。
- **修改内容：**
  - `AgentDecision` 增加 `needs_guess`，控制器增加 `NEEDS_GUESS` 状态，与运行失败区分；
  - 面板显示推理依据，棋盘用橙色边框标出目标格；
  - “AI”菜单可切换逻辑 AI 与随机 AI，默认改为逻辑 AI；
  - `BoardWidget` 只对样式有变化的格子重设样式表。
- **关键决策：** 首次翻开由规则引擎保证安全，因此开局翻中央不算猜测；只使用单个数字的规则，不做多数字组合与总雷数推理，后者属 M7。
- **性能：** 高级棋盘单次刷新由约 55 毫秒降至约 3 毫秒（Linux offscreen），原速度会使 20 步/秒播放占满主线程。

### 042：M6 测试与验证（2026-12-29）

- **自动测试：** 全量 pytest 232 passed（新增 75 项），Python 3.12 与 3.13 均通过；Ruff lint、Ruff format、mypy strict（37 个源文件）通过。
- **批量对局：** 初、中、高级各 200 局，踩雷 0 次；无需猜测即完成的比例分别为 62%、20.5%、0.5%，其余停在“需要猜测”；单次决策最长约 5 毫秒。
- **渲染检查：** offscreen 截图确认经典与深色主题下推理依据、橙色边框和“需要猜测”状态显示正常。
- **遗留：** Windows 实机外观待按 `TESTING.md` 第 14 节确认；改动未提交 Git。下一步为 M7（概率 AI）。

### 043：实现 M7 概率 AI（2026-12-29）

- **前置确认：** 用户反馈 M6 没有问题。远程仓库仍为 `4a33186`，M6 改动尚未提交；本机文件与上轮写回内容一致。
- **新增文件：** `src/minesweeper/ai/probability.py`（局部估算与精确求解器）、`src/minesweeper/ai/levels.py`（简单、普通、困难、专家）、`tests/ai/test_probability.py`、`tests/ai/boards.py`（测试共用棋盘构造）。
- **求解方法：** 数字转为“若干格中恰有 N 雷”的约束，按共享格拆成独立分量；约束相同的格子合并计数，回溯时合并剩余需求相同的分支；各分量再按总雷数与非边界格的组合数加权，全程使用整数计数，风险 0 和 1 是精确结论。
- **性能保护：** 单分量状态数上限 200000，单次思考时间上限可选 0.2/1/3 秒，可随时取消；超限分量退化为局部估算，已完成的分量结果跨回合缓存。耗时与状态数保存在 `ExpertAgent.last_analysis` 并写入调试日志。
- **其他修改：** 主窗口的 AI 决策默认改到后台线程，且只用一个线程，避免同一 AI 被并发调用；关闭窗口时取消并等待后台任务；“AI”菜单增加四档难度和专家思考上限；`logic_agent.py` 拆出可复用函数，行为不变。
- **关键决策：** 简单难度采用“只避开已证明的雷”，而非纯随机，否则在 M8 中几步就会踩雷；默认仍为不猜测的逻辑 AI；风险相同时优先选周围未翻开格最少的，再按坐标，保证可复现。

### 044：M7 测试与验证（2026-12-29）

- **自动测试：** 全量 pytest 315 passed（新增 83 项），Python 3.12 与 3.13 均通过；Ruff lint、Ruff format、mypy strict（39 个源文件）通过。过程中 `tests/ai/boards.py` 一行超长，已修正。
- **正确性：** 60 组随机小棋盘的概率与暴力枚举逐格一致；批量对局中每次踩雷都发生在标注为猜测的步骤。
- **胜率（各 500 局，初/中/高级）：** 简单 35.4%/0%/0%，普通 80.8%/46.0%/1.6%，困难 86.4%/59.4%/2.2%，专家 95.8%/85.6%/49.0%。专家全部为精确计算，单次决策最长约 10 毫秒。
- **响应性：** 人为构造的 24×30 最坏局面中，后台思考 3 秒时界面最长停顿 33 毫秒，进程内存峰值约 254 MB。
- **遗留：** Windows 实机外观待按 `TESTING.md` 第 15 节确认；M6、M7 改动均未提交 Git。下一步为 M8（人机对战模式）。

### 045：实现 M8 人机对战模式（2026-12-29）

- **前置确认：** 远程仓库已有提交 `573deed`（M6、M7），内容与上轮写回一致，本轮在其基础上开发。
- **新增文件：** `src/minesweeper/battle/`（对战规则与数据模型，不依赖 Qt）、`src/minesweeper/ui/battle_window.py`、`src/minesweeper/persistence/atomic.py`、`src/minesweeper/persistence/battle_log.py`、`tests/battle/test_match.py`、`tests/ui/test_battle_window.py`。
- **修改内容：** “AI”菜单增加“人机对战”；`BoardWidget` 支持自定义格子大小；`AgentController.start` 支持首步延迟；设置文件的原子写入抽出为公共函数，行为不变。
- **关键决策：**
  - 双方雷位相同，对战中显示 AI 棋盘会让玩家照抄，因此只显示进度，结束后揭晓；暂停时同时隐藏玩家棋盘；
  - 双方由程序自动翻开棋盘中央作为统一安全起点，解决首次点击位置不同导致棋盘不同的问题；
  - 先完成者在 0.05 秒平局窗口过后才定胜负，踩雷则立即判负；
  - AI 首步和暂停恢复后都先等待一个完整间隔，避免借暂停突破限速；
  - AI 出错的对局作废不计分，对战成绩不计入最佳成绩；
  - 使用独立窗口，避免主窗口继续膨胀；屏幕宽度不足时优先缩小 AI 棋盘。
- **跳过：** 共享棋盘模式 5 项按计划待独立竞速稳定后再决定，保持未勾选。

### 046：M8 测试与验证（2026-12-29）

- **自动测试：** 全量 pytest 341 passed（新增 26 项），Python 3.12 与 3.13 均通过；Ruff lint、Ruff format、mypy strict（45 个源文件）通过。过程中 mypy 报告一处阶段比较的类型收窄错误，改用对战结果判断后通过。
- **真实计时运行（Linux offscreen）：** 从主窗口打开对战，倒计时 2.9 秒，普通 AI 以 5 步/秒完成 16 步，相邻动作最小间隔 0.206 秒，未超过限速，日志正常写入。
- **日志重放：** 测试按保存的种子、起点和动作重建双方棋盘，最终状态与原局一致。
- **渲染检查：** offscreen 截图确认初级（经典主题）和高级（深色主题，1340 像素宽）布局正常。
- **遗留：** Windows 实机外观待按 `TESTING.md` 第 15、16 节确认；改动未提交 Git。下一步为 M9（回放与统计）。

### 047：增加右键点击数字快速展开（2026-12-29）

- **需求：** 用户要求右键点击数字时翻开周围格子。理解为与双击相同的快速展开：周围旗数等于数字时才翻开其余邻格，旗帜插错仍会踩雷。
- **实现：** `BoardWidget` 收到右键时，若目标是已翻开的数字则发出快速展开请求，否则仍为插旗/取消旗帜；单机、人机对战、联机客户端共用该控件，规则引擎和服务器未改动。
- **测试：** 新增 2 项，覆盖右键分流，以及主窗口中旗数不符时不变、相符时展开；全量 pytest 343 passed，Ruff 与 mypy strict 通过。
- **遗留：** 待 Windows 实机确认；与 M8 改动一并未提交 Git。

### 048：实现 M9 回放与统计（2026-12-30）

- **前置确认：** 远程仓库已有提交 `200336d`（M8 与右键快速展开），内容与上轮写回一致，本轮在其基础上开发。
- **新增文件：** `src/minesweeper/history/`（记录、记录器、回放、统计、SQLite 存储，不依赖 Qt）、`src/minesweeper/ui/` 下的 `history_service.py`、`history_text.py`、`history_window.py`、`replay_window.py`、`side_panel.py`（自对战窗口抽出）、`tests/history/`、`tests/ui/test_history.py`。
- **修改内容：** 主窗口自动记录单机与观看 AI 的完整对局，“游戏”菜单增加“历史与统计”；对战改为存入同一历史库；AI 决策增加 `guess` 标记和 `AI_VERSION`；主窗口默认使用已知随机种子建局。
- **关键决策：**
  - 三种模式共用一种记录格式（版本 2），可读取 M8 的版本 1 日志；旧日志未区分猜测，相关统计显示为空，不做推断；
  - 回放逐步核对每个动作的结果，并用最终棋盘指纹校验，不一致时拒绝回放；
  - 数据库读写全部在单个后台线程，关闭程序时最多等待 5 秒写完；
  - 数据库不可写时暂存为 JSON 并自动补录；损坏的数据库改名保留，不删除；
  - 只记录玩到结束的对局；逻辑 AI 停在“需要猜测”记为未获胜；AI 出错的对战不计入统计；联机对局由服务器管理，不在本地记录。

### 049：M9 测试与验证（2026-12-30）

- **自动测试：** 全量 pytest 390 passed，Python 3.12 与 3.13 均通过；Ruff lint、Ruff format、mypy strict（56 个源文件）通过。
- **失败与修复：** 首次全量为 2 failed / 388 passed。其一为真实缺陷：数据库版本较新时，错误处理读取不存在的错误码而再次出错，导致记录未转存，已修复；其二为测试在插旗的安全格上无法继续，属测试写法问题。
- **兼容性：** 用提交 `200336d` 的代码生成真实 M8 日志作为测试样本，导入和回放均一致。
- **性能（Linux）：** 5000 局的历史库读取列表约 4 毫秒、统计约 39 毫秒、保存一局约 2 毫秒，文件约 37 MB；校验一局高级对战约 7 毫秒；真实事件循环下打开历史窗口约 30 毫秒完成加载。
- **渲染检查：** offscreen 截图确认历史列表、统计页、单棋盘与双棋盘回放显示正常。
- **遗留：** Windows 实机外观待按 `TESTING.md` 第 15～17 节确认；改动未提交 Git。下一步为 M10（Windows 发布）。

### 050：屏幕适配与鼠标响应优化（2026-12-30）

- **反馈：** 用户指出人机对战需要适配屏幕，且鼠标响应很慢。
- **原因：** 棋盘每格是一个独立按钮。每次点击都要遍历全部按钮，翻开大片时逐个重设样式表；按下时没有反馈，插旗要等松开才生效；按下后滑出格子再松开，点击会被丢弃。窗口尺寸固定，且选择格子大小时未考虑屏幕高度。
- **实现：** `BoardWidget` 改为整块自绘控件，只重绘变化的格子；左键按下立即显示凹下并随鼠标移动，右键按下即插旗；新增 `src/minesweeper/ui/window_fit.py`，按屏幕可用区域选择格子大小；主窗口、对战、回放、联机窗口均可拉伸和最大化。对战空间不足时优先缩小 AI 棋盘。删除不再使用的 `cell_button.py` 及其测试。
- **实测（Linux offscreen，高级棋盘，含处理与重绘）：** 插旗由约 8 毫秒降至约 2.6 毫秒，首次翻开大片由约 21～25 毫秒降至约 8～11 毫秒，对战中插旗由约 10 毫秒降至约 3.7 毫秒。Windows 实机耗时未测量。
- **测试：** 全量 pytest 414 passed，Python 3.12 与 3.13 均通过；Ruff 与 mypy strict 通过。过程中发现并修复嵌套布局尺寸缓存、退出观看模式后窗口无法缩回两个问题。
- **遗留：** Windows 实机效果待按 `TESTING.md` 第 18 节确认；局域网对战 B/S 方案待用户确认；M9 与本次改动均未提交 Git。

### 051：实现局域网网页对战与易用化（2026-12-30）

- **需求：** 用户要求先做 B/S。远程仓库已有提交 `b198af5`（M9 与界面优化），本轮在其基础上开发。
- **新增文件：** `src/minesweeper/server/` 下的 `agents.py`（服务器端 AI）、`network.py`（局域网地址与搜索）、`embedded.py`（内嵌服务器）、`web/play.html`（网页对战）；`src/minesweeper/client/host_window.py`；`tests/server/test_rooms.py`、`tests/server/test_network.py`。
- **修改内容：** 昵称进入、离开与移除、房主交接、无人房间 10 分钟后清理、连接状态；桌面客户端改用昵称并支持搜索、加 AI、重连；主窗口增加“联机”菜单；四档 AI 的构造表移到 `minesweeper.ai.AGENT_LEVELS` 供对战窗口与服务器共用。网页对战位于 `/`，原 Web 管理台移到 `/console`。
- **依赖：** fastapi、httpx、uvicorn、websockets 改为必需依赖，新增 segno（二维码）；取消 `server` 可选依赖组。
- **修复的原有问题：**
  - 比赛快照向所有玩家公开种子，可据此推算全部雷位；改为对局结束后才公布；
  - 桌面联机客户端无法取消旗帜，且踩中的雷没有标红；
  - 比赛开始后，原有玩家无法重新进入；
  - 客户端会经过系统代理访问局域网地址；改为直连。
- **关键决策：** 昵称只允许文字、数字、下划线和连字符，页面只以文本方式插入服务器内容；二维码只编码本服务器的地址；会话保存在标签页内，因此每个窗口是独立玩家；不支持公网。

### 052：局域网网页对战测试与验证（2026-12-30）

- **自动测试：** 全量 pytest 443 passed（新增 29 项），Python 3.12 与 3.13 均通过；Ruff 与 mypy strict（60 个源文件）通过。Ruff 配置允许中文标点。
- **真实浏览器验证（Chromium，非自动测试）：** 模拟一台电脑和一台触屏手机加一个 AI 完成整局，确认同名玩家区分、插旗与取消、长按、点按、刷新恢复、断网重连、胜负显示、再来一局和房主交接，页面无脚本错误；电脑端每次点击往返平均约 60 毫秒。
- **渲染检查：** 截图确认网页（浅色电脑、深色手机）、房主窗口和桌面客户端显示正常；修正了桌面客户端棋盘过小与玩家名截断。
- **遗留：** 未在 Windows、真实手机和两台设备之间测试；改动未提交 Git。下一步为 M10。
