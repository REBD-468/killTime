"""Main application window and desktop game controller."""

from collections.abc import Callable, Mapping
from random import SystemRandom
from typing import TYPE_CHECKING, Protocol

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QCloseEvent, QKeyEvent
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedLayout,
    QVBoxLayout,
    QWidget,
)

from minesweeper.ai import (
    AgentDecision,
    EasyAgent,
    ExpertAgent,
    HardAgent,
    LogicAgent,
    MinesweeperAgent,
    NormalAgent,
    RandomAgent,
)
from minesweeper.audio import QtSoundPlayer, SoundPlayer
from minesweeper.battle import Side
from minesweeper.core import (
    BEGINNER,
    EXPERT,
    INTERMEDIATE,
    Action,
    ActionResult,
    ActionType,
    Difficulty,
    GameStatus,
    MinesweeperGame,
    Position,
)
from minesweeper.history import AgentInfo, GameRecorder
from minesweeper.persistence import AppRepository, AppSettings, JsonAppRepository
from minesweeper.ui.agent_controller import (
    AgentController,
    AgentRunState,
    DecisionExecutor,
    RejectedDecision,
    ThreadedExecutor,
)
from minesweeper.ui.agent_panel import AgentPanel
from minesweeper.ui.battle_window import BattleWindow
from minesweeper.ui.board_widget import BoardWidget
from minesweeper.ui.custom_difficulty_dialog import CustomDifficultyDialog
from minesweeper.ui.history_service import HistoryService
from minesweeper.ui.history_text import NEEDS_GUESS
from minesweeper.ui.history_window import HistoryWindow
from minesweeper.ui.themes import get_theme
from minesweeper.ui.window_fit import fit_window

if TYPE_CHECKING:
    from minesweeper.client.host_window import HostWindow
    from minesweeper.client.online_window import OnlineWindow

AgentFactory = Callable[[], MinesweeperAgent]
GameFactory = Callable[[Difficulty], MinesweeperGame]
THINK_SECONDS = (0.2, 1.0, 3.0)
DialogFactory = Callable[[Difficulty, QWidget], CustomDifficultyDialog]


def new_game(difficulty: Difficulty) -> MinesweeperGame:
    """Create a random game whose seed is known, so that it can be replayed."""
    return MinesweeperGame(difficulty, seed=SystemRandom().getrandbits(32))


class NotificationSink(Protocol):
    """Non-blocking result and record presentation boundary."""

    def show_result(self, parent: QWidget, title: str, message: str) -> None: ...

    def show_records(self, parent: QWidget, records: Mapping[str, int]) -> None: ...


class QtNotificationSink:
    """Display application information without blocking the event loop."""

    def show_result(self, parent: QWidget, title: str, message: str) -> None:
        box = QMessageBox(QMessageBox.Icon.Information, title, message, parent=parent)
        box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        box.open()

    def show_records(self, parent: QWidget, records: Mapping[str, int]) -> None:
        lines = []
        for label, key in (("初级", "beginner"), ("中级", "intermediate"), ("高级", "expert")):
            seconds = records.get(key)
            lines.append(f"{label}:{'暂无' if seconds is None else f'{seconds} 秒'}")
        self.show_result(parent, "最佳成绩", "\n".join(lines))


class MainWindow(QMainWindow):
    """Classic Minesweeper window backed by the pure rule engine."""

    def __init__(
        self,
        difficulty: Difficulty | None = None,
        *,
        game_factory: GameFactory | None = None,
        repository: AppRepository | None = None,
        sound_player: SoundPlayer | None = None,
        notifier: NotificationSink | None = None,
        dialog_factory: DialogFactory | None = None,
        agent_factory: AgentFactory | None = None,
        agent_executor: DecisionExecutor | None = None,
        history: HistoryService | None = None,
    ) -> None:
        super().__init__()
        self.setObjectName("mainWindow")
        self.setWindowTitle("经典扫雷")
        self._repository = repository or JsonAppRepository()
        stored = self._repository.load().settings
        self._difficulty = difficulty or stored.difficulty
        self._theme = get_theme(stored.theme)
        self._sound_enabled = stored.sound_enabled
        self._game_factory = game_factory or new_game
        self._sound_player = sound_player or QtSoundPlayer(self)
        self._notifier = notifier or QtNotificationSink()
        self._dialog_factory = dialog_factory or CustomDifficultyDialog
        self._game = self._game_factory(self._difficulty)
        self._exploded: Position | None = None
        self._elapsed_seconds = 0
        self._paused = False
        self._terminal_handled = False
        self._animation_step = 0
        self._watching_agent = False
        self._chosen_cell_size: int | None = None
        self._fitted_size = QSize()
        self._fitted_cell_size = BoardWidget.CELL_SIZE
        self._agent_factory: AgentFactory = agent_factory or LogicAgent
        self._think_seconds = 1.0
        self._battle_window: BattleWindow | None = None
        self._history = history or HistoryService(parent=self)
        self._history.save_failed.connect(self._report_save_failure)
        self._history_failure_shown = False
        self._history_window: HistoryWindow | None = None
        self._host_window: HostWindow | None = None
        self._online_window: OnlineWindow | None = None
        self._recorder = GameRecorder(Side.PLAYER)

        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._tick_timer)
        self._animation_timer = QTimer(self)
        self._animation_timer.setInterval(140)
        self._animation_timer.timeout.connect(self._advance_win_animation)

        self._mine_counter = self._create_counter("mineCounter")
        self._time_counter = self._create_counter("timeCounter")
        self._reset_button = QPushButton("🙂")
        self._reset_button.setObjectName("resetButton")
        self._reset_button.setFixedSize(40, 36)
        self._reset_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._reset_button.clicked.connect(self.reset_game)

        self._agent_panel = AgentPanel()
        self._agent_panel.hide()
        self._threaded_executor = ThreadedExecutor(self)
        self._agent_controller = AgentController(
            lambda: self._agent_factory(),
            lambda: self._game.public_state(),
            self._apply_agent_action,
            executor=agent_executor or self._threaded_executor,
            interval_ms=self._agent_panel.interval_ms,
            parent=self,
        )
        self._agent_controller.state_changed.connect(self._sync_agent_view)
        self._agent_controller.action_applied.connect(self._show_agent_action)
        self._agent_controller.action_rejected.connect(self._show_agent_rejection)
        self._agent_panel.toggle_requested.connect(self._toggle_agent)
        self._agent_panel.step_requested.connect(self._agent_controller.step)
        self._agent_panel.stop_requested.connect(self._agent_controller.stop)
        self._agent_panel.interval_changed.connect(self._agent_controller.set_interval)

        self._status_panel = self._create_status_panel()
        self._board = self._create_board(self._difficulty)
        self._pause_label = QLabel("已暂停\n按 P 继续")
        self._pause_label.setObjectName("pauseOverlay")
        self._pause_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._board_container = QWidget()
        self._board_stack = QStackedLayout(self._board_container)
        self._board_stack.setContentsMargins(0, 0, 0, 0)
        self._board_stack.addWidget(self._board)
        self._board_stack.addWidget(self._pause_label)
        self._board_stack.setCurrentWidget(self._board)

        self._central = QWidget()
        self._central.setObjectName("gamePanel")
        root_layout = QVBoxLayout(self._central)
        root_layout.setContentsMargins(8, 8, 8, 8)
        root_layout.setSpacing(7)
        root_layout.addWidget(self._status_panel)
        root_layout.addWidget(self._board_container, 1)
        root_layout.addWidget(self._agent_panel)
        self.setCentralWidget(self._central)

        self._difficulty_actions: dict[str, QAction] = {}
        self._theme_actions: dict[str, QAction] = {}
        self._create_menu()
        self._apply_theme()
        self._sync_view()
        self._sync_agent_view()
        self._fit_to_contents()

    @property
    def game(self) -> MinesweeperGame:
        return self._game

    @property
    def board(self) -> BoardWidget:
        return self._board

    @property
    def difficulty(self) -> Difficulty:
        return self._difficulty

    @property
    def elapsed_seconds(self) -> int:
        return self._elapsed_seconds

    @property
    def timer_active(self) -> bool:
        return self._timer.isActive()

    @property
    def mine_counter_text(self) -> str:
        return self._mine_counter.text()

    @property
    def time_counter_text(self) -> str:
        return self._time_counter.text()

    @property
    def face_text(self) -> str:
        return self._reset_button.text()

    @property
    def paused(self) -> bool:
        return self._paused

    @property
    def theme_name(self) -> str:
        return self._theme.name

    @property
    def sound_enabled(self) -> bool:
        return self._sound_enabled

    @property
    def animation_active(self) -> bool:
        return self._animation_timer.isActive()

    @property
    def watching_agent(self) -> bool:
        return self._watching_agent

    @property
    def agent_controller(self) -> AgentController:
        return self._agent_controller

    @property
    def agent_panel(self) -> AgentPanel:
        return self._agent_panel

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._online_window is not None:
            self._online_window.close()
        if self._host_window is not None and not self._host_window.close():
            event.ignore()  # The player chose to keep hosting.
            return
        if self._battle_window is not None:
            self._battle_window.close()
        if self._history_window is not None:
            self._history_window.close()
        self._agent_controller.stop()
        self._threaded_executor.wait(1000)
        self._history.wait(5000)
        super().closeEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_F2:
            self.reset_game()
            event.accept()
            return
        if event.key() == Qt.Key.Key_P:
            self.toggle_pause()
            event.accept()
            return
        super().keyPressEvent(event)

    def reset_game(self) -> None:
        """Start a fresh game at the current difficulty."""
        self._agent_controller.reset()
        self._timer.stop()
        self._stop_animation()
        self._elapsed_seconds = 0
        self._exploded = None
        self._paused = False
        self._terminal_handled = False
        self._start_recording()
        self._game = self._game_factory(self._difficulty)
        self._board_stack.setCurrentWidget(self._board)
        self._sync_view()

    def select_difficulty(self, difficulty: Difficulty) -> None:
        """Switch difficulty, rebuild the board, and persist the selection."""
        self._agent_controller.reset()
        self._difficulty = difficulty
        self._timer.stop()
        self._stop_animation()
        self._elapsed_seconds = 0
        self._exploded = None
        self._paused = False
        self._terminal_handled = False
        self._start_recording()
        self._game = self._game_factory(difficulty)

        old_board = self._board
        self._remember_scale()
        self._board = self._create_board(difficulty)
        self._board_stack.replaceWidget(old_board, self._board)
        self._board_stack.setCurrentWidget(self._board)
        old_board.deleteLater()

        for action in self._difficulty_actions.values():
            action.setChecked(action.data() == difficulty.name)
        self._save_settings()
        self._sync_view()
        self._fit_to_contents()

    def choose_custom_difficulty(self) -> None:
        dialog = self._dialog_factory(self._difficulty, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.select_difficulty(dialog.difficulty)

    def set_watching_agent(self, enabled: bool) -> None:
        """Enter or leave watch mode, always with a fresh game."""
        if enabled == self._watching_agent:
            return
        self._remember_scale()
        self._watching_agent = enabled
        self._watch_action.setChecked(enabled)
        self._agent_panel.setVisible(enabled)
        self.reset_game()
        self._fit_to_contents()

    def select_agent(self, factory: AgentFactory) -> None:
        """Choose who plays in watch mode; an agent game in progress starts over."""
        self._agent_factory = factory
        if self._watching_agent:
            self.reset_game()

    @property
    def battle_window(self) -> BattleWindow | None:
        return self._battle_window

    def open_battle(self) -> None:
        """Show the battle window, pausing whatever is being played here."""
        self._pause_play()
        if self._battle_window is None or not self._battle_window.isVisible():
            if self._battle_window is not None:
                self._battle_window.deleteLater()
            self._battle_window = BattleWindow(
                self._difficulty,
                theme=self._theme,
                think_seconds=self._think_seconds,
                play_sound=self._play_sound,
                save_record=self._history.save,
            )
        self._battle_window.show()
        self._battle_window.activateWindow()

    @property
    def history_window(self) -> HistoryWindow | None:
        return self._history_window

    def open_history(self) -> None:
        """Show past games, pausing whatever is being played here."""
        self._pause_play()
        if self._history_window is None:
            self._history_window = HistoryWindow(self._history, theme=self._theme)
        else:
            self._history_window.refresh()
        self._history_window.show()
        self._history_window.activateWindow()

    @property
    def host_window(self) -> "HostWindow | None":
        return self._host_window

    @property
    def online_window(self) -> "OnlineWindow | None":
        return self._online_window

    def open_host(self) -> None:
        """Host games for the local network."""
        # The server libraries load only when needed, so the game itself starts fast.
        from minesweeper.client.host_window import HostWindow

        self._pause_play()
        if self._host_window is None or not self._host_window.isVisible():
            self._host_window = HostWindow(open_client=self.open_online)
        self._host_window.show()
        self._host_window.activateWindow()

    def open_online(self, url: str | None = None) -> None:
        """Join a game on the local network; without an address, search for one."""
        from minesweeper.client.arena_client import ArenaClient
        from minesweeper.client.online_window import OnlineWindow

        self._pause_play()
        if self._online_window is None or not self._online_window.isVisible():
            self._online_window = OnlineWindow(ArenaClient(url) if url else None)
            if url is None:
                self._online_window.search()
        self._online_window.show()
        self._online_window.activateWindow()

    def _pause_play(self) -> None:
        if self._watching_agent:
            self._agent_controller.pause()
        elif not self._paused:
            self.toggle_pause()

    def set_think_seconds(self, seconds: float) -> None:
        """Limit how long the expert agent may think per move, from the next game on."""
        self._think_seconds = seconds
        if self._watching_agent:
            self.reset_game()

    def _create_expert_agent(self) -> ExpertAgent:
        return ExpertAgent(time_limit=self._think_seconds)

    def toggle_pause(self) -> None:
        if self._watching_agent:
            if self._agent_controller.state is AgentRunState.RUNNING:
                self._agent_controller.pause()
            elif self._agent_controller.state is AgentRunState.PAUSED:
                self._agent_controller.start()
            return
        if self._game.status is not GameStatus.ACTIVE:
            return
        self._paused = not self._paused
        if self._paused:
            self._timer.stop()
            self._recorder.pause()
            self._board_stack.setCurrentWidget(self._pause_label)
        else:
            self._recorder.resume()
            self._board_stack.setCurrentWidget(self._board)
            if self._elapsed_seconds < 999:
                self._timer.start()
        self._sync_pause_action()

    def select_theme(self, name: str) -> None:
        self._theme = get_theme(name)
        self._apply_theme()
        self._save_settings()

    def set_sound_enabled(self, enabled: bool) -> None:
        self._sound_enabled = enabled
        self._sound_action.setChecked(enabled)
        self._save_settings()

    def show_best_times(self) -> None:
        self._notifier.show_records(self, self._repository.all_best_times())

    def _create_board(self, difficulty: Difficulty) -> BoardWidget:
        board = BoardWidget(difficulty.rows, difficulty.columns, theme=self._theme)
        board.reveal_requested.connect(self._reveal)
        board.flag_requested.connect(self._toggle_flag)
        board.chord_requested.connect(self._chord)
        return board

    def _create_counter(self, object_name: str) -> QLabel:
        label = QLabel("000")
        label.setObjectName(object_name)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setFixedSize(72, 36)
        return label

    def _create_status_panel(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("statusPanel")
        panel.setFrameStyle(QFrame.Shape.Panel | QFrame.Shadow.Sunken)
        layout = QHBoxLayout(panel)
        layout.setContentsMargins(7, 5, 7, 5)
        layout.addWidget(self._mine_counter)
        layout.addStretch()
        layout.addWidget(self._reset_button)
        layout.addStretch()
        layout.addWidget(self._time_counter)
        return panel

    def _create_menu(self) -> None:
        game_menu = self.menuBar().addMenu("游戏(&G)")
        game_menu.addAction("重新开始(&R)\tF2", self.reset_game)
        self._pause_action = game_menu.addAction("暂停(&P)\tP", self.toggle_pause)
        self._pause_action.setEnabled(False)
        game_menu.addSeparator()

        action_group = QActionGroup(self)
        action_group.setExclusive(True)
        for label, difficulty in (
            ("初级 (&B)", BEGINNER),
            ("中级 (&I)", INTERMEDIATE),
            ("高级 (&E)", EXPERT),
        ):
            action = game_menu.addAction(label)
            action.setCheckable(True)
            action.setData(difficulty.name)
            action.setChecked(difficulty.name == self._difficulty.name)
            action.triggered.connect(
                lambda checked=False, selected=difficulty: self.select_difficulty(selected)
            )
            action_group.addAction(action)
            self._difficulty_actions[difficulty.name] = action
        custom_action = game_menu.addAction("自定义(&C)…", self.choose_custom_difficulty)
        custom_action.setCheckable(True)
        custom_action.setData("custom")
        custom_action.setChecked(self._difficulty.name == "custom")
        action_group.addAction(custom_action)
        self._difficulty_actions["custom"] = custom_action
        game_menu.addSeparator()
        game_menu.addAction("最佳成绩(&T)…", self.show_best_times)
        game_menu.addAction("历史与统计(&H)…", self.open_history)

        agent_menu = self.menuBar().addMenu("AI(&A)")
        agent_menu.addAction("人机对战(&B)…", self.open_battle)
        agent_menu.addSeparator()
        self._watch_action = agent_menu.addAction("观看 AI(&W)")
        self._watch_action.setCheckable(True)
        self._watch_action.toggled.connect(self.set_watching_agent)
        agent_menu.addSeparator()
        agent_group = QActionGroup(self)
        agent_group.setExclusive(True)
        agents: tuple[tuple[str, AgentFactory], ...] = (
            ("随机 AI", RandomAgent),
            ("逻辑 AI(不猜测)", LogicAgent),
            ("简单 AI", EasyAgent),
            ("普通 AI", NormalAgent),
            ("困难 AI", HardAgent),
            ("专家 AI", self._create_expert_agent),
        )
        for label, factory in agents:
            action = agent_menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(factory == self._agent_factory)
            action.triggered.connect(
                lambda checked=False, selected=factory: self.select_agent(selected)
            )
            agent_group.addAction(action)
        agent_menu.addSeparator()
        think_menu = agent_menu.addMenu("专家思考上限(&T)")
        think_group = QActionGroup(self)
        think_group.setExclusive(True)
        for seconds in THINK_SECONDS:
            action = think_menu.addAction(f"{seconds:g} 秒")
            action.setCheckable(True)
            action.setChecked(seconds == self._think_seconds)
            action.triggered.connect(
                lambda checked=False, selected=seconds: self.set_think_seconds(selected)
            )
            think_group.addAction(action)

        network_menu = self.menuBar().addMenu("联机(&N)")
        network_menu.addAction("创建局域网对战(&C)…", self.open_host)
        network_menu.addAction("加入局域网对战(&J)…", lambda: self.open_online())

        settings_menu = self.menuBar().addMenu("设置(&S)")
        theme_group = QActionGroup(self)
        theme_group.setExclusive(True)
        for label, name in (("经典主题", "classic"), ("深色主题", "dark")):
            action = settings_menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(name == self._theme.name)
            action.triggered.connect(
                lambda checked=False, selected=name: self.select_theme(selected)
            )
            theme_group.addAction(action)
            self._theme_actions[name] = action
        settings_menu.addSeparator()
        self._sound_action = settings_menu.addAction("启用音效")
        self._sound_action.setCheckable(True)
        self._sound_action.setChecked(self._sound_enabled)
        self._sound_action.toggled.connect(self.set_sound_enabled)

    def _reveal(self, position: Position) -> None:
        if self._paused or self._watching_agent:
            return
        was_ready = self._game.status is GameStatus.READY
        result = self._game.apply_action(Action(ActionType.REVEAL, position))
        if result.accepted and was_ready and result.status_after is GameStatus.ACTIVE:
            self._timer.start()
        self._handle_result(result, "reveal")

    def _toggle_flag(self, position: Position) -> None:
        if self._paused or self._watching_agent:
            return
        flagged = self._board.cell_state(position) == "flagged"
        action_type = ActionType.UNFLAG if flagged else ActionType.FLAG
        result = self._game.apply_action(Action(action_type, position))
        self._handle_result(result, "flag")

    def _chord(self, position: Position) -> None:
        if self._paused or self._watching_agent:
            return
        result = self._game.apply_action(Action(ActionType.CHORD, position))
        self._handle_result(result, "reveal")

    def _toggle_agent(self) -> None:
        if self._agent_controller.state is AgentRunState.RUNNING:
            self._agent_controller.pause()
            return
        if self._agent_controller.state not in {AgentRunState.IDLE, AgentRunState.PAUSED}:
            self.reset_game()
        self._agent_controller.start()

    def _apply_agent_action(self, action: Action) -> ActionResult:
        result = self._game.apply_action(action)
        flagging = action.action_type in {ActionType.FLAG, ActionType.UNFLAG}
        decision = self._agent_controller.current_decision
        self._handle_result(
            result,
            "flag" if flagging else "reveal",
            guess=decision is not None and decision.guess,
        )
        self._sync_agent_clock()
        return result

    def _show_agent_action(self, decision: AgentDecision, result: ActionResult) -> None:
        verb = {
            ActionType.REVEAL: "翻开",
            ActionType.FLAG: "插旗",
            ActionType.UNFLAG: "取消旗帜",
            ActionType.CHORD: "快速展开",
        }[result.action.action_type]
        position = result.action.position
        text = (
            f"第 {self._agent_controller.action_count} 步:{verb} "
            f"{position.row + 1} 行 {position.column + 1} 列"
        )
        self._agent_panel.show_action(text, decision.reason)
        self._board.set_highlight(position)

    def _show_agent_rejection(self, rejection: RejectedDecision) -> None:
        self._agent_panel.show_action("已拒绝一个非法动作", rejection.reason)

    def _sync_agent_view(self) -> None:
        state = self._agent_controller.state
        text = {
            AgentRunState.IDLE: "准备就绪",
            AgentRunState.RUNNING: "运行中",
            AgentRunState.PAUSED: "已暂停",
            AgentRunState.STOPPED: "已停止",
            AgentRunState.FINISHED: ("胜利" if self._game.status is GameStatus.WON else "踩到地雷"),
            AgentRunState.NEEDS_GUESS: f"需要猜测,{self._agent_controller.message}",
            AgentRunState.FAILED: self._agent_controller.message,
        }[state]
        self._agent_panel.show_status(state, f"AI 状态:{text}")
        if state is AgentRunState.IDLE:
            self._agent_panel.show_action("尚未行动")
            self._board.set_highlight(None)
        elif state is AgentRunState.NEEDS_GUESS and self._game.status is GameStatus.ACTIVE:
            self._save_to_history(NEEDS_GUESS)
        self._sync_agent_clock()
        self._sync_pause_action()

    def _sync_agent_clock(self) -> None:
        """Count time only while the agent is actually running."""
        if not self._watching_agent:
            return
        if self._agent_controller.state is AgentRunState.RUNNING:
            self._recorder.resume()
        else:
            self._recorder.pause()
        counting = (
            self._agent_controller.state is AgentRunState.RUNNING
            and self._game.status is GameStatus.ACTIVE
            and self._elapsed_seconds < 999
        )
        if not counting:
            self._timer.stop()
        elif not self._timer.isActive():
            self._timer.start()

    def _handle_result(
        self, result: ActionResult, sound: str, *, guess: bool | None = None
    ) -> None:
        if not result.accepted:
            return
        self._recorder.add(result.action, result.status_after, guess)
        if result.exploded is not None:
            self._exploded = result.exploded
        terminal = self._game.status in {GameStatus.WON, GameStatus.LOST}
        if terminal:
            self._timer.stop()
            self._paused = False
            self._board_stack.setCurrentWidget(self._board)
        self._sync_view()
        self._play_sound(sound)
        if terminal and not self._terminal_handled:
            self._terminal_handled = True
            self._handle_terminal_state()

    def _start_recording(self) -> None:
        self._recorder = GameRecorder(Side.AGENT if self._watching_agent else Side.PLAYER)

    def _save_to_history(self, reason: str) -> None:
        if self._game.seed is None:  # Such a game could not be replayed.
            return
        agent = self._agent_controller.agent if self._watching_agent else None
        info = None
        if agent is not None:
            info = AgentInfo(
                name=agent.name.removesuffix(" AI"),
                actions_per_second=round(1000 / max(1, self._agent_controller.interval_ms), 3),
                think_seconds=self._think_seconds if isinstance(agent, ExpertAgent) else None,
            )
        self._history.save(self._recorder.finish(self._game, reason, info))

    def _report_save_failure(self, message: str) -> None:
        """Tell the player once; the games themselves are unaffected."""
        if not self._history_failure_shown:
            self._history_failure_shown = True
            self._notifier.show_result(self, "历史记录", message)

    def _handle_terminal_state(self) -> None:
        self._save_to_history("completed" if self._game.status is GameStatus.WON else "exploded")
        if self._watching_agent:
            # The panel reports the result; agent games never count as the player's record.
            won = self._game.status is GameStatus.WON
            self._play_sound("win" if won else "loss")
            if won:
                self._start_win_animation()
            return
        if self._game.status is GameStatus.WON:
            is_record = self._repository.record_best_time(self._difficulty, self._elapsed_seconds)
            self._play_sound("win")
            self._start_win_animation()
            message = f"完成用时:{self._elapsed_seconds} 秒"
            if is_record:
                message += "\n刷新了最佳成绩!"
            self._notifier.show_result(self, "胜利", message)
        else:
            self._play_sound("loss")
            self._notifier.show_result(self, "游戏结束", "很遗憾,你踩到地雷了。")

    def _sync_view(self) -> None:
        state = self._game.public_state()
        self._board.render_state(state, exploded=self._exploded)
        self._mine_counter.setText(self._format_counter(state.remaining_mines, allow_negative=True))
        self._time_counter.setText(self._format_counter(self._elapsed_seconds))
        self._reset_button.setText(
            {GameStatus.WON: "😎", GameStatus.LOST: "😵"}.get(state.status, "🙂")
        )
        self._sync_pause_action()

    def _sync_pause_action(self) -> None:
        paused = self._paused
        enabled = self._game.status is GameStatus.ACTIVE
        if self._watching_agent:
            paused = self._agent_controller.state is AgentRunState.PAUSED
            enabled = paused or self._agent_controller.state is AgentRunState.RUNNING
        self._pause_action.setEnabled(enabled)
        self._pause_action.setText("继续(&P)\tP" if paused else "暂停(&P)\tP")

    def _tick_timer(self) -> None:
        if self._paused or self._game.status is not GameStatus.ACTIVE:
            return
        self._elapsed_seconds = min(999, self._elapsed_seconds + 1)
        self._time_counter.setText(self._format_counter(self._elapsed_seconds))
        if self._elapsed_seconds == 999:
            self._timer.stop()

    def _apply_theme(self) -> None:
        theme = self._theme
        self._central.setStyleSheet(
            f"#gamePanel {{ background: {theme.panel}; color: {theme.text}; }}"
            f"#pauseOverlay {{ background: {theme.revealed}; color: {theme.text}; "
            "font: bold 24px 'Microsoft YaHei'; }"
        )
        counter_style = (
            f"background: {theme.counter_background}; color: {theme.counter_text}; "
            f"border: 2px inset {theme.light_border}; font: bold 25px 'Consolas';"
        )
        self._mine_counter.setStyleSheet(counter_style)
        self._time_counter.setStyleSheet(counter_style)
        self._reset_button.setStyleSheet(
            f"font-size: 21px; background: {theme.raised}; color: {theme.text};"
        )
        self._pause_label.setStyleSheet(
            f"background: {theme.revealed}; color: {theme.text}; font: bold 24px 'Microsoft YaHei';"
        )
        self._board.set_theme(theme)
        self._agent_panel.set_theme(theme)
        if self._battle_window is not None:
            self._battle_window.set_theme(theme)
        if self._history_window is not None:
            self._history_window.set_theme(theme)
        for name, action in self._theme_actions.items():
            action.setChecked(name == theme.name)

    def _save_settings(self) -> None:
        self._repository.save_settings(
            AppSettings(self._difficulty, self._theme.name, self._sound_enabled)
        )

    def _play_sound(self, event: str) -> None:
        if self._sound_enabled:
            self._sound_player.play(event)

    def _start_win_animation(self) -> None:
        self._animation_step = 0
        self._animation_timer.start()

    def _advance_win_animation(self) -> None:
        self._animation_step += 1
        highlighted = self._animation_step % 2 == 1
        color = self._theme.accent if highlighted else self._theme.raised
        self._reset_button.setStyleSheet(
            f"font-size: 21px; background: {color}; color: {self._theme.text};"
        )
        if self._animation_step >= 6:
            self._stop_animation()

    def _stop_animation(self) -> None:
        self._animation_timer.stop()
        if hasattr(self, "_reset_button"):
            self._reset_button.setStyleSheet(
                f"font-size: 21px; background: {self._theme.raised}; color: {self._theme.text};"
            )

    @staticmethod
    def _format_counter(value: int, *, allow_negative: bool = False) -> str:
        if allow_negative and value < 0:
            return f"-{min(99, abs(value)):02d}"
        return f"{min(999, max(0, value)):03d}"

    def _remember_scale(self) -> None:
        """Keep the cell size that the player chose by resizing the window."""
        if self.isMaximized() or self.size() == self._fitted_size:
            return
        # Ignore the pixel or so that a changing label can add to the window.
        if abs(self._board.cell_size - self._fitted_cell_size) > 1:
            self._chosen_cell_size = self._board.cell_size

    def _fit_to_contents(self) -> None:
        fit_window(self, [self._board], cell_size=self._chosen_cell_size)
        self._fitted_size = self.size()
        self._fitted_cell_size = self._board.preferred_cell_size
