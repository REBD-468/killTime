"""Window for racing an agent on an identical board."""

import logging
from collections.abc import Callable
from random import SystemRandom

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QCloseEvent, QGuiApplication, QKeyEvent
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QStackedLayout,
    QVBoxLayout,
    QWidget,
)

from minesweeper.ai import EasyAgent, ExpertAgent, HardAgent, MinesweeperAgent, NormalAgent
from minesweeper.battle import (
    BattleConfig,
    BattleMatch,
    BattlePhase,
    BattleReason,
    BattleResult,
    Side,
)
from minesweeper.core import (
    BEGINNER,
    EXPERT,
    INTERMEDIATE,
    Action,
    ActionResult,
    ActionType,
    CellState,
    Difficulty,
    MinesweeperGame,
    Position,
)
from minesweeper.persistence import BattleLogStore
from minesweeper.ui.agent_controller import (
    AgentController,
    AgentRunState,
    DecisionExecutor,
    ThreadedExecutor,
)
from minesweeper.ui.board_widget import BoardWidget
from minesweeper.ui.themes import CLASSIC, Theme

logger = logging.getLogger(__name__)

AgentBuilder = Callable[[float], MinesweeperAgent]

LEVELS: tuple[tuple[str, AgentBuilder], ...] = (
    ("简单", lambda think_seconds: EasyAgent()),
    ("普通", lambda think_seconds: NormalAgent()),
    ("困难", lambda think_seconds: HardAgent()),
    ("专家", lambda think_seconds: ExpertAgent(time_limit=think_seconds)),
)
SPEEDS = (0.5, 1.0, 2.0, 3.0, 5.0)


class SidePanel(QFrame):
    """One contestant's clock, counters, progress, and board."""

    def __init__(self, title: str, cover_text: str) -> None:
        super().__init__()
        self.setFrameStyle(QFrame.Shape.Panel | QFrame.Shadow.Sunken)
        self._title = QLabel(title)
        self._stats = QLabel()
        self._progress = QProgressBar()
        self._progress.setRange(0, 100)
        self._cover = QLabel(cover_text)
        self._cover.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._cover.setWordWrap(True)
        self._container = QWidget()
        self._stack = QStackedLayout(self._container)
        self._stack.addWidget(self._cover)
        self.board: BoardWidget | None = None

        header = QHBoxLayout()
        header.addWidget(self._title)
        header.addStretch()
        header.addWidget(self._stats)
        layout = QVBoxLayout(self)
        layout.addLayout(header)
        layout.addWidget(self._progress)
        layout.addWidget(self._container, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addStretch()

    @property
    def covered(self) -> bool:
        return self._stack.currentWidget() is self._cover

    @property
    def stats_text(self) -> str:
        return self._stats.text()

    @property
    def progress_value(self) -> int:
        return self._progress.value()

    def set_title(self, title: str) -> None:
        self._title.setText(title)

    def set_board(self, board: BoardWidget) -> None:
        if self.board is not None:
            self._stack.removeWidget(self.board)
            self.board.deleteLater()
        self.board = board
        self._stack.addWidget(board)
        self._container.setFixedSize(board.size())

    def set_covered(self, covered: bool, text: str = "") -> None:
        if covered:
            self._cover.setText(text)
        assert self.board is not None
        self._stack.setCurrentWidget(self._cover if covered else self.board)

    def show_stats(self, seconds: float, progress: float, mines: int, actions: int) -> None:
        self._stats.setText(f"雷 {mines}  步数 {actions}  {seconds:.1f} 秒")
        # Rounding down keeps 100% for a finished board.
        self._progress.setValue(int(progress * 100))

    def set_theme(self, theme: Theme) -> None:
        self._cover.setStyleSheet(
            f"background: {theme.revealed}; color: {theme.text}; font: bold 16px;"
        )
        if self.board is not None:
            self.board.set_theme(theme)


class BattleWindow(QMainWindow):
    """Configure, run, and score battles. Settings are locked while one is open."""

    COUNTDOWN_SECONDS = 3
    REFRESH_MS = 50

    def __init__(
        self,
        difficulty: Difficulty = BEGINNER,
        *,
        theme: Theme = CLASSIC,
        think_seconds: float = 1.0,
        play_sound: Callable[[str], None] = lambda event: None,
        log_store: BattleLogStore | None = None,
        executor: DecisionExecutor | None = None,
        seed_factory: Callable[[], int] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("battleWindow")
        self.setWindowTitle("人机对战")
        self._theme = theme
        self._think_seconds = think_seconds
        self._play_sound = play_sound
        self._log_store = log_store or BattleLogStore()
        self._seed_factory = seed_factory or (lambda: SystemRandom().getrandbits(32))
        self._match: BattleMatch | None = None
        self._countdown = 0
        self._concluded = False
        self._score = {"player": 0, "agent": 0, "tie": 0}
        self._threaded_executor = ThreadedExecutor(self)
        self._controller = AgentController(
            self._create_agent,
            lambda: self._require_match().public_state(Side.AGENT),
            self._apply_agent_action,
            executor=executor or self._threaded_executor,
            parent=self,
        )
        self._controller.state_changed.connect(self._handle_agent_state)

        self._countdown_timer = QTimer(self)
        self._countdown_timer.setInterval(1000)
        self._countdown_timer.timeout.connect(self._advance_countdown)
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setInterval(self.REFRESH_MS)
        self._refresh_timer.timeout.connect(self._refresh)

        self._difficulty_box = self._create_box("battleDifficulty")
        choices = [("初级", BEGINNER), ("中级", INTERMEDIATE), ("高级", EXPERT)]
        if difficulty not in [item for _, item in choices]:
            choices.append(
                (f"自定义 {difficulty.rows}x{difficulty.columns}/{difficulty.mines}", difficulty)
            )
        for label, item in choices:
            self._difficulty_box.addItem(label, item)
        self._difficulty_box.setCurrentIndex([item for _, item in choices].index(difficulty))
        self._level_box = self._create_box("battleLevel")
        self._level_box.addItems([label for label, _ in LEVELS])
        self._level_box.setCurrentText("普通")
        self._speed_box = self._create_box("battleSpeed")
        for speed in SPEEDS:
            self._speed_box.addItem(f"{speed:g} 步/秒", speed)
        self._speed_box.setCurrentIndex(SPEEDS.index(1.0))
        self._difficulty_box.currentIndexChanged.connect(self._show_setup)
        self._level_box.currentIndexChanged.connect(self._show_setup)

        self._start_button = self._create_button("开始对战", "battleStart", self.start_battle)
        self._pause_button = self._create_button("暂停", "battlePause", self.toggle_pause)
        self._surrender_button = self._create_button("放弃", "battleSurrender", self.surrender)
        self._score_label = QLabel()
        self._score_label.setObjectName("battleScore")
        self._status_label = QLabel()
        self._status_label.setObjectName("battleStatus")
        self._status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._player_panel = SidePanel("你", "")
        self._agent_panel = SidePanel("AI", "")

        settings = QHBoxLayout()
        for caption, box in (
            ("棋盘", self._difficulty_box),
            ("AI 难度", self._level_box),
            ("AI 速度", self._speed_box),
        ):
            settings.addWidget(QLabel(caption))
            settings.addWidget(box)
        settings.addStretch()
        controls = QHBoxLayout()
        for button in (self._start_button, self._pause_button, self._surrender_button):
            controls.addWidget(button)
        controls.addStretch()
        controls.addWidget(self._score_label)
        boards = QHBoxLayout()
        boards.addWidget(self._player_panel)
        boards.addWidget(self._agent_panel)

        self._central = QWidget()
        self._central.setObjectName("battlePanel")
        layout = QVBoxLayout(self._central)
        layout.addLayout(settings)
        layout.addLayout(controls)
        layout.addWidget(self._status_label)
        layout.addLayout(boards)
        self.setCentralWidget(self._central)
        self._show_score()
        self._show_setup()
        self.set_theme(theme)

    @property
    def match(self) -> BattleMatch | None:
        return self._match

    @property
    def controller(self) -> AgentController:
        return self._controller

    @property
    def player_panel(self) -> SidePanel:
        return self._player_panel

    @property
    def agent_panel(self) -> SidePanel:
        return self._agent_panel

    @property
    def status_text(self) -> str:
        return self._status_label.text()

    @property
    def score_text(self) -> str:
        return self._score_label.text()

    @property
    def battle_open(self) -> bool:
        """Whether a countdown or an undecided battle is in progress."""
        return self._match is not None and self._match.phase is not BattlePhase.FINISHED

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_P:
            self.toggle_pause()
            event.accept()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event: QCloseEvent) -> None:
        """Abandon an open battle without scoring or logging it."""
        self._countdown_timer.stop()
        self._refresh_timer.stop()
        self._match = None
        self._controller.reset()
        self._threaded_executor.wait(1000)
        super().closeEvent(event)

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        disabled = theme.dark_border if theme.name == CLASSIC.name else theme.light_border
        self._central.setStyleSheet(
            f"#battlePanel {{ background: {theme.panel}; }}"
            f"QLabel {{ color: {theme.text}; }}"
            f"#battleStatus {{ font: bold 18px; }}"
            f"QPushButton, QComboBox {{ background: {theme.raised}; color: {theme.text}; "
            f"border: 1px solid {theme.dark_border}; padding: 4px 8px; }}"
            f"QPushButton:disabled, QComboBox:disabled {{ color: {disabled}; }}"
            f"QComboBox QAbstractItemView {{ background: {theme.raised}; color: {theme.text}; }}"
            f"QProgressBar {{ color: {theme.text}; background: {theme.revealed}; "
            f"border: 1px solid {theme.dark_border}; text-align: center; }}"
            f"QProgressBar::chunk {{ background: {theme.accent}; }}"
        )
        self._player_panel.set_theme(theme)
        self._agent_panel.set_theme(theme)

    def start_battle(self) -> None:
        """Lock the settings, deal a fresh board, and count down."""
        if self.battle_open:
            return
        speed = self._speed_box.currentData()
        self._match = BattleMatch(
            BattleConfig(
                difficulty=self._difficulty_box.currentData(),
                seed=self._seed_factory(),
                agent_name=self._level_box.currentText(),
                agent_actions_per_second=speed,
                agent_think_seconds=self._think_seconds,
            )
        )
        self._controller.reset()
        self._controller.set_interval(round(1000 / speed))
        self._countdown = self.COUNTDOWN_SECONDS
        self._concluded = False
        self._status_label.setText(f"准备 {self._countdown}")
        self._render_boards()
        self._cover_boards()
        self._show_stats()
        self._sync_controls()
        self._countdown_timer.start()

    def toggle_pause(self) -> None:
        match = self._match
        if match is None:
            return
        if match.phase is BattlePhase.RUNNING:
            match.pause()
            if match.result is not None:  # It was decided just before the click.
                self._refresh()
                return
            self._refresh_timer.stop()
            self._controller.pause()
            self._status_label.setText("已暂停")
        elif match.phase is BattlePhase.PAUSED:
            match.resume()
            self._refresh_timer.start()
            self._start_agent()
            self._status_label.setText("对战中")
        else:
            return
        self._cover_boards()
        self._show_stats()
        self._sync_controls()

    def surrender(self) -> None:
        if self._match is not None:
            self._match.surrender(Side.PLAYER)
            self._refresh()

    def _advance_countdown(self) -> None:
        self._countdown -= 1
        if self._countdown > 0:
            self._status_label.setText(f"准备 {self._countdown}")
            return
        self._countdown_timer.stop()
        self._require_match().begin()
        self._status_label.setText("对战中")
        self._render_boards()
        self._cover_boards()
        self._sync_controls()
        self._refresh_timer.start()
        self._start_agent()
        self._refresh()

    def _start_agent(self) -> None:
        # Waiting a full turn first keeps the speed limit across starts and pauses.
        self._controller.start(delay_ms=self._controller.interval_ms)

    def _create_agent(self) -> MinesweeperAgent:
        config = self._require_match().config
        return dict(LEVELS)[config.agent_name](config.agent_think_seconds)

    def _require_match(self) -> BattleMatch:
        if self._match is None:
            raise RuntimeError("no battle has been started")
        return self._match

    def _apply_agent_action(self, action: Action) -> ActionResult:
        return self._require_match().apply(Side.AGENT, action)

    def _handle_agent_state(self, state: AgentRunState) -> None:
        if self._match is None:
            return
        if state in {AgentRunState.FAILED, AgentRunState.NEEDS_GUESS}:
            self._match.void()
        if state in {AgentRunState.FAILED, AgentRunState.NEEDS_GUESS, AgentRunState.FINISHED}:
            self._refresh()

    def _reveal(self, position: Position) -> None:
        self._play(Action(ActionType.REVEAL, position), "reveal")

    def _toggle_flag(self, position: Position) -> None:
        if self._match is None:
            return
        state = self._match.public_state(Side.PLAYER).cell_at(position).state
        kind = ActionType.UNFLAG if state is CellState.FLAGGED else ActionType.FLAG
        self._play(Action(kind, position), "flag")

    def _chord(self, position: Position) -> None:
        self._play(Action(ActionType.CHORD, position), "reveal")

    def _play(self, action: Action, sound: str) -> None:
        if self._match is None:
            return
        result = self._match.apply(Side.PLAYER, action)
        if result.accepted:
            self._render(Side.PLAYER, result.exploded)
            self._play_sound(sound)
        self._refresh()

    def _refresh(self) -> None:
        """Update both clocks and conclude the battle once it is decided."""
        match = self._match
        if match is None:
            return
        match.update()
        self._show_stats()
        if match.phase is BattlePhase.FINISHED and not self._concluded:
            self._conclude(match)

    def _conclude(self, match: BattleMatch) -> None:
        result = match.result
        assert result is not None
        self._concluded = True
        self._refresh_timer.stop()
        self._controller.reset()
        for side in Side:
            exploded = None
            if result.reason is BattleReason.EXPLODED and result.winner is side.opponent:
                exploded = next(
                    entry.action.position for entry in reversed(match.actions) if entry.side is side
                )
            self._render(side, exploded)
        self._player_panel.set_covered(False)
        self._agent_panel.set_covered(False)
        if result.counts:
            self._score["tie" if result.winner is None else result.winner.value] += 1
            self._play_sound("loss" if result.winner is Side.AGENT else "win")
        self._status_label.setText(self._describe(result, match))
        self._show_score()
        self._sync_controls()
        try:
            self._log_store.save(match.to_record())
        except OSError:
            logger.exception("Could not save the battle log")
            self._status_label.setText(f"{self._status_label.text()} (对战日志保存失败)")

    @staticmethod
    def _describe(result: BattleResult, match: BattleMatch) -> str:
        if result.reason is BattleReason.AGENT_FAILED:
            return "AI 出错,本局不计分"
        if result.reason is BattleReason.TIED:
            return "平局:双方几乎同时完成"
        player_won = result.winner is Side.PLAYER
        if result.reason is BattleReason.EXPLODED:
            return "你赢了:AI 踩到地雷" if player_won else "AI 获胜:你踩到地雷"
        if result.reason is BattleReason.SURRENDERED:
            return "AI 获胜:你放弃了本局"
        assert result.winner is not None
        seconds = match.elapsed(result.winner)
        rest = match.progress(result.winner.opponent)
        if player_won:
            return f"你赢了:{seconds:.2f} 秒完成,AI 进度 {rest:.0%}"
        return f"AI 获胜:{seconds:.2f} 秒完成,你的进度 {rest:.0%}"

    def _show_setup(self) -> None:
        """Preview an empty board for the chosen settings."""
        if self.battle_open:
            return
        self._match = None
        difficulty = self._difficulty_box.currentData()
        player_size, agent_size = self._cell_sizes(difficulty)
        blank = MinesweeperGame(difficulty).public_state()
        for panel, size in ((self._player_panel, player_size), (self._agent_panel, agent_size)):
            if (
                panel.board is None
                or (panel.board.rows, panel.board.columns) != (difficulty.rows, difficulty.columns)
                or panel.board.cell_size != size
            ):
                panel.set_board(
                    BoardWidget(
                        difficulty.rows, difficulty.columns, theme=self._theme, cell_size=size
                    )
                )
                assert panel.board is not None
                if panel is self._player_panel:
                    panel.board.reveal_requested.connect(self._reveal)
                    panel.board.flag_requested.connect(self._toggle_flag)
                    panel.board.chord_requested.connect(self._chord)
                else:
                    panel.board.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            assert panel.board is not None
            panel.board.render_state(blank)
            panel.set_covered(False)
            panel.show_stats(0, 0, difficulty.mines, 0)
        self._agent_panel.set_title(f"AI({self._level_box.currentText()})")
        self._status_label.setText("选择设置后开始对战")
        self._sync_controls()
        self._fit_to_contents()

    def _render_boards(self) -> None:
        for side in Side:
            self._render(side)

    def _render(self, side: Side, exploded: Position | None = None) -> None:
        board = self._panel(side).board
        assert board is not None
        board.render_state(self._require_match().public_state(side), exploded=exploded)

    def _cover_boards(self) -> None:
        """Hide what would be unfair to see.

        Both boards are identical, so the agent's board would reveal safe cells to the player.
        Pausing hides the player's board too, so that it gives no free thinking time.
        """
        paused = self._require_match().phase is BattlePhase.PAUSED
        self._player_panel.set_covered(paused, "已暂停\n按 P 继续")
        self._agent_panel.set_covered(True, "双方棋盘相同\n结束后显示 AI 棋盘")

    def _show_stats(self) -> None:
        match = self._require_match()
        for side in Side:
            self._panel(side).show_stats(
                match.elapsed(side),
                match.progress(side),
                match.public_state(side).remaining_mines
                if side is Side.PLAYER
                else match.config.difficulty.mines,
                match.action_count(side),
            )

    def _show_score(self) -> None:
        score = self._score
        self._score_label.setText(
            f"比分  你 {score['player']} : {score['agent']} AI  平局 {score['tie']}"
        )

    def _panel(self, side: Side) -> SidePanel:
        return self._player_panel if side is Side.PLAYER else self._agent_panel

    def _sync_controls(self) -> None:
        phase = None if self._match is None else self._match.phase
        active = phase in {BattlePhase.RUNNING, BattlePhase.PAUSED}
        for box in (self._difficulty_box, self._level_box, self._speed_box):
            box.setEnabled(not self.battle_open)
        self._start_button.setEnabled(not self.battle_open)
        self._start_button.setText("再来一局" if phase is BattlePhase.FINISHED else "开始对战")
        self._pause_button.setEnabled(active)
        self._pause_button.setText("继续" if phase is BattlePhase.PAUSED else "暂停")
        self._surrender_button.setEnabled(active)

    @staticmethod
    def _cell_sizes(difficulty: Difficulty) -> tuple[int, int]:
        """Shrink the agent's board first so that both fit side by side on the screen."""
        full = BoardWidget.CELL_SIZE
        screen = QGuiApplication.primaryScreen()
        available = screen.availableGeometry().width() - 100 if screen else 1200
        for player, agent in ((full, full), (full, 20), (full, 14), (24, 14), (20, 12)):
            if (player + agent) * difficulty.columns <= available:
                return player, agent
        return 20, 12

    def _create_box(self, object_name: str) -> QComboBox:
        box = QComboBox()
        box.setObjectName(object_name)
        return box

    def _create_button(
        self, text: str, object_name: str, action: Callable[[], None]
    ) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName(object_name)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.clicked.connect(lambda checked=False: action())
        return button

    def _fit_to_contents(self) -> None:
        layout = self._central.layout()
        if layout is not None:
            layout.activate()
        self._central.adjustSize()
        self.setFixedSize(self._central.sizeHint())
