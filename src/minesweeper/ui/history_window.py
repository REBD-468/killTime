"""Browse finished games, their details, and statistics."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMainWindow,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from minesweeper.history import (
    ActorStatistics,
    GameMode,
    GameRecord,
    GameSummary,
    HistoryStatistics,
    ReplayError,
    verify_record,
)
from minesweeper.persistence import difficulty_key
from minesweeper.ui.history_service import HistoryService
from minesweeper.ui.history_text import (
    MODE_NAMES,
    agent_name,
    difficulty_name,
    local_time,
    result_text,
    side_name,
)
from minesweeper.ui.replay_window import ReplayWindow
from minesweeper.ui.side_panel import window_style
from minesweeper.ui.themes import CLASSIC, Theme

GAME_COLUMNS = ("开始时间", "模式", "棋盘", "AI", "结果", "用时", "步数")
STATISTICS_COLUMNS = (
    "玩家",
    "棋盘",
    "局数",
    "胜率",
    "平均完成",
    "最快完成",
    "平均步数",
    "确定性动作",
    "猜测次数",
    "猜测成功率",
)


class HistoryWindow(QMainWindow):
    """Read-only view of the stored games."""

    def __init__(
        self,
        service: HistoryService,
        *,
        theme: Theme = CLASSIC,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("历史与统计")
        self._service = service
        self._theme = theme
        self._games: list[GameSummary] = []
        self._record: GameRecord | None = None
        self._replay_window: ReplayWindow | None = None
        service.overview_ready.connect(self._show_overview)
        service.record_ready.connect(self._show_record)
        service.query_failed.connect(self._show_failure)
        service.saved.connect(self._refresh_if_visible)

        self._mode_box = QComboBox()
        self._mode_box.setObjectName("historyMode")
        self._mode_box.addItem("全部模式", None)
        for mode, label in MODE_NAMES.items():
            self._mode_box.addItem(label, mode)
        self._mode_box.currentIndexChanged.connect(self.refresh)
        self._status_label = QLabel()
        self._status_label.setObjectName("historyStatus")

        self._games_table = self._create_table("historyGames", GAME_COLUMNS)
        self._games_table.itemSelectionChanged.connect(self._load_selected)
        self._games_table.doubleClicked.connect(lambda index: self.open_replay())
        self._detail_label = QLabel()
        self._detail_label.setObjectName("historyDetail")
        self._detail_label.setAlignment(Qt.AlignmentFlag.AlignTop)
        self._detail_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._detail_label.setMinimumHeight(self.fontMetrics().lineSpacing() * 6)
        self._replay_button = QPushButton("回放")
        self._replay_button.setObjectName("historyReplay")
        self._replay_button.clicked.connect(lambda: self.open_replay())

        self._streak_label = QLabel()
        self._streak_label.setObjectName("historyStreak")
        self._statistics_table = self._create_table("historyStatistics", STATISTICS_COLUMNS)

        games_page = QWidget()
        games_layout = QVBoxLayout(games_page)
        games_layout.addWidget(self._games_table, 1)
        detail_row = QHBoxLayout()
        detail_row.addWidget(self._detail_label, 1)
        detail_row.addWidget(self._replay_button, alignment=Qt.AlignmentFlag.AlignTop)
        games_layout.addLayout(detail_row)
        statistics_page = QWidget()
        statistics_layout = QVBoxLayout(statistics_page)
        statistics_layout.addWidget(self._streak_label)
        statistics_layout.addWidget(self._statistics_table, 1)
        self._tabs = QTabWidget()
        self._tabs.addTab(games_page, "历史对局")
        self._tabs.addTab(statistics_page, "统计")

        header = QHBoxLayout()
        header.addWidget(self._mode_box)
        header.addWidget(self._status_label, 1)
        self._central = QWidget()
        self._central.setObjectName("windowPanel")
        layout = QVBoxLayout(self._central)
        layout.addLayout(header)
        layout.addWidget(self._tabs, 1)
        self.setCentralWidget(self._central)
        self.resize(860, 560)
        self.set_theme(theme)
        self._clear_record("选择一局查看详情")
        self.refresh()

    @property
    def status_text(self) -> str:
        return self._status_label.text()

    @property
    def detail_text(self) -> str:
        return self._detail_label.text()

    @property
    def streak_text(self) -> str:
        return self._streak_label.text()

    @property
    def games_table(self) -> QTableWidget:
        return self._games_table

    @property
    def statistics_table(self) -> QTableWidget:
        return self._statistics_table

    @property
    def replay_window(self) -> ReplayWindow | None:
        return self._replay_window

    def closeEvent(self, event: QCloseEvent) -> None:
        self._close_replay()
        super().closeEvent(event)

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self._central.setStyleSheet(
            window_style(theme)
            + f"QTabWidget::pane {{ border: 1px solid {theme.dark_border}; }}"
            + f"QTabWidget > QWidget {{ background: {theme.panel}; }}"
            + f"QTabBar::tab {{ background: {theme.panel}; color: {theme.text}; "
            f"border: 1px solid {theme.dark_border}; padding: 5px 14px; }}"
            f"QTabBar::tab:selected {{ background: {theme.accent}; color: #101010; }}"
            f"QTableWidget {{ background: {theme.revealed}; color: {theme.text}; "
            f"gridline-color: {theme.dark_border}; }}"
            f"QTableWidget::item:selected {{ background: {theme.accent}; color: #101010; }}"
            f"QHeaderView::section, QTableCornerButton::section {{ background: {theme.raised}; "
            f"color: {theme.text}; border: 1px solid {theme.dark_border}; padding: 3px; }}"
        )

    def refresh(self) -> None:
        """Reload the list and statistics for the chosen mode."""
        self._status_label.setText("正在读取…")
        self._service.request_overview(self._mode_box.currentData())

    def _refresh_if_visible(self) -> None:
        if self.isVisible():
            self.refresh()

    def open_replay(self) -> None:
        """Replay the selected game after checking that it reproduces the original."""
        if self._record is None:
            return
        try:
            verify_record(self._record)
        except ReplayError as error:
            self._status_label.setText(f"无法回放:记录与重建结果不一致({error})")
            return
        self._close_replay()
        self._replay_window = ReplayWindow(self._record, theme=self._theme)
        self._replay_window.show()

    def _close_replay(self) -> None:
        if self._replay_window is not None:
            self._replay_window.close()
            self._replay_window.deleteLater()
            self._replay_window = None

    def _show_overview(
        self, mode: GameMode | None, games: list[GameSummary], statistics: HistoryStatistics
    ) -> None:
        if mode is not self._mode_box.currentData():
            return  # The filter changed while this was loading.
        selected = self._selected_id()
        self._games = games
        self._status_label.setText(
            f"最近 {len(games)} 局" if games else "还没有记录,完成一局后会出现在这里"
        )
        self._games_table.blockSignals(True)
        self._fill(
            self._games_table,
            [
                (
                    local_time(game.started_at),
                    MODE_NAMES[game.mode],
                    difficulty_name(game.difficulty),
                    agent_name(game.agent) if game.agent else "—",
                    result_text(game.mode, game.winner, game.reason),
                    f"{game.elapsed:.2f} 秒",
                    str(game.actions),
                )
                for game in games
            ],
        )
        self._games_table.clearSelection()
        self._games_table.blockSignals(False)
        ids = [game.game_id for game in games]
        if selected in ids:
            self._games_table.selectRow(ids.index(selected))
        else:
            self._clear_record("选择一局查看详情")

        self._streak_label.setText(
            f"你的连胜:当前 {statistics.current_streak},最佳 {statistics.best_streak}"
        )
        self._fill(self._statistics_table, [_statistics_row(row) for row in statistics.actors])

    def _selected_id(self) -> int | None:
        rows = self._games_table.selectionModel().selectedRows()
        return self._games[rows[0].row()].game_id if rows else None

    def _load_selected(self) -> None:
        game_id = self._selected_id()
        self._clear_record("选择一局查看详情" if game_id is None else "正在读取…")
        if game_id is not None:
            self._service.request_record(game_id)

    def _show_record(self, game_id: int, record: GameRecord) -> None:
        if game_id != self._selected_id():
            return
        self._record = record
        self._replay_button.setEnabled(True)
        self._detail_label.setText(_details(record))

    def _show_failure(self, message: str) -> None:
        self._status_label.setText(message)

    def _clear_record(self, text: str) -> None:
        self._record = None
        self._replay_button.setEnabled(False)
        self._detail_label.setText(text)

    @staticmethod
    def _create_table(object_name: str, columns: tuple[str, ...]) -> QTableWidget:
        table = QTableWidget(0, len(columns))
        table.setObjectName(object_name)
        table.setHorizontalHeaderLabels(columns)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        table.verticalHeader().hide()
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        return table

    @staticmethod
    def _fill(table: QTableWidget, rows: list[tuple[str, ...]]) -> None:
        table.setRowCount(len(rows))
        for row, values in enumerate(rows):
            for column, value in enumerate(values):
                table.setItem(row, column, QTableWidgetItem(value))
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)


def _statistics_row(row: ActorStatistics) -> tuple[str, ...]:
    def seconds(value: float | None) -> str:
        return "—" if value is None else f"{value:.2f} 秒"

    def share(value: float | None) -> str:
        return "—" if value is None else f"{value:.1%}"

    is_agent = row.actor is not None
    return (
        agent_name(row.actor) if is_agent else "你",
        "全部" if row.difficulty is None else difficulty_name(row.difficulty),
        str(row.games),
        share(row.win_rate),
        seconds(row.average_seconds),
        seconds(row.best_seconds),
        f"{row.average_actions:.1f}",
        share(row.certain_rate),
        str(row.guesses) if is_agent else "—",
        share(row.guess_success_rate),
    )


def _details(record: GameRecord) -> str:
    board = record.difficulty
    lines = [
        f"{MODE_NAMES[record.mode]}  "
        f"{result_text(record.mode, record.winner, record.reason)}  "
        f"{local_time(record.started_at)}",
        f"棋盘:{difficulty_name(difficulty_key(board))} {board.rows}x{board.columns},"
        f"{board.mines} 雷,种子 {record.seed}",
    ]
    if record.agent is not None:
        agent = record.agent
        parts = [agent_name(agent.name)]
        if agent.version is not None:
            parts.append(f"版本 {agent.version}")
        if agent.actions_per_second is not None:
            parts.append(f"{agent.actions_per_second:g} 步/秒")
        if agent.think_seconds is not None:
            parts.append(f"思考上限 {agent.think_seconds:g} 秒")
        lines.append("AI:" + ",".join(parts))
    for side, summary in record.sides.items():
        guesses = sum(bool(entry.guess) for entry in record.actions if entry.side is side)
        lines.append(
            f"{side_name(side, record)}:进度 {int(summary.progress * 100)}%,"
            f"{summary.elapsed:.2f} 秒,{summary.actions} 步"
            + (f",猜测 {guesses} 次" if guesses else "")
        )
    lines.append(f"游戏版本 {record.game_version},规则版本 {record.rules_version}")
    return "\n".join(lines)
