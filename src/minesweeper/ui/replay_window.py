"""Play back a recorded game."""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QCloseEvent, QKeyEvent
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from minesweeper.battle import Side
from minesweeper.core import GameStatus
from minesweeper.history import GameRecord, Replay
from minesweeper.ui.board_widget import BoardWidget
from minesweeper.ui.history_text import ACTION_NAMES, side_name
from minesweeper.ui.side_panel import SidePanel, window_style
from minesweeper.ui.themes import CLASSIC, Theme
from minesweeper.ui.window_fit import fit_window

SPEEDS = (0.5, 1.0, 2.0, 4.0, 8.0)


class ReplayWindow(QMainWindow):
    """Show every board of a record at any point in time."""

    # Long thinking pauses are shortened, and simultaneous actions stay distinguishable.
    MAX_GAP_SECONDS = 2.0
    MIN_DELAY_MS = 40

    def __init__(
        self, record: GameRecord, *, theme: Theme = CLASSIC, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("对局回放")
        self._replay = Replay(record)
        self._playing = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._advance)

        self._panels: dict[Side, SidePanel] = {}
        boards = QHBoxLayout()
        for side in self._replay.sides:
            panel = SidePanel(side_name(side, record), "")
            board = BoardWidget(record.difficulty.rows, record.difficulty.columns, theme=theme)
            board.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            panel.set_board(board)
            panel.set_covered(False)
            panel.set_theme(theme)
            boards.addWidget(panel, 1)
            self._panels[side] = panel

        self._action_label = QLabel()
        self._action_label.setObjectName("replayAction")
        self._slider = QSlider(Qt.Orientation.Horizontal)
        self._slider.setObjectName("replayPosition")
        self._slider.setRange(0, self._replay.length)
        self._slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._slider.valueChanged.connect(self._slide)
        self._start_button = self._create_button("开头", "replayStart")
        self._start_button.clicked.connect(lambda: self.seek(0))
        self._back_button = self._create_button("上一步", "replayBack")
        self._back_button.clicked.connect(lambda: self.seek(self._replay.position - 1))
        self._play_button = self._create_button("播放", "replayPlay")
        self._play_button.clicked.connect(lambda: self.toggle_playing())
        self._next_button = self._create_button("下一步", "replayNext")
        self._next_button.clicked.connect(lambda: self.seek(self._replay.position + 1))
        self._end_button = self._create_button("结尾", "replayEnd")
        self._end_button.clicked.connect(lambda: self.seek(self._replay.length))
        self._speed_box = QComboBox()
        self._speed_box.setObjectName("replaySpeed")
        self._speed_box.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        for speed in SPEEDS:
            self._speed_box.addItem(f"{speed:g} 倍速", speed)
        self._speed_box.setCurrentIndex(SPEEDS.index(1.0))
        self._speed_box.currentIndexChanged.connect(self._change_speed)

        controls = QHBoxLayout()
        controls.setSpacing(4)
        for button in (
            self._start_button,
            self._back_button,
            self._play_button,
            self._next_button,
            self._end_button,
        ):
            controls.addWidget(button)
        settings = QHBoxLayout()
        settings.addWidget(self._slider, 1)
        settings.addWidget(self._speed_box)
        central = QWidget()
        central.setObjectName("windowPanel")
        layout = QVBoxLayout(central)
        layout.addLayout(boards, 1)
        layout.addWidget(self._action_label)
        layout.addLayout(settings)
        layout.addLayout(controls)
        central.setStyleSheet(window_style(theme))
        self.setCentralWidget(central)
        self._show_position()
        fit_window(self, [panel.board for panel in self._panels.values() if panel.board])

    @property
    def replay(self) -> Replay:
        return self._replay

    @property
    def playing(self) -> bool:
        return self._playing

    @property
    def action_text(self) -> str:
        return self._action_label.text()

    def panel(self, side: Side) -> SidePanel:
        return self._panels[side]

    def closeEvent(self, event: QCloseEvent) -> None:
        self._stop()
        super().closeEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        keys = {
            Qt.Key.Key_Left: lambda: self.seek(self._replay.position - 1),
            Qt.Key.Key_Right: lambda: self.seek(self._replay.position + 1),
            Qt.Key.Key_Home: lambda: self.seek(0),
            Qt.Key.Key_End: lambda: self.seek(self._replay.length),
            Qt.Key.Key_Space: self.toggle_playing,
        }
        action = keys.get(Qt.Key(event.key()))
        if action is None:
            super().keyPressEvent(event)
            return
        action()
        event.accept()

    def seek(self, position: int) -> None:
        """Jump to a position and stop playing."""
        self._stop()
        self._replay.seek(position)
        self._show_position()

    def toggle_playing(self) -> None:
        if self._playing:
            self._stop()
        else:
            if self._replay.position == self._replay.length:
                self._replay.seek(0)
            self._playing = True
            self._schedule()
        self._show_position()

    def _stop(self) -> None:
        self._playing = False
        self._timer.stop()

    def _advance(self) -> None:
        self._replay.step()
        if self._replay.position == self._replay.length:
            self._stop()
        else:
            self._schedule()
        self._show_position()

    def _schedule(self) -> None:
        actions, position = self._replay.record.actions, self._replay.position
        if position >= len(actions):
            self._stop()
            return
        previous = actions[position - 1].elapsed if position else 0.0
        gap = min(self.MAX_GAP_SECONDS, actions[position].elapsed - previous)
        speed = self._speed_box.currentData()
        self._timer.start(max(self.MIN_DELAY_MS, round(gap * 1000 / speed)))

    def _change_speed(self) -> None:
        if self._playing:
            self._schedule()

    def _slide(self, value: int) -> None:
        if value != self._replay.position:
            self.seek(value)

    def _show_position(self) -> None:
        replay, entry = self._replay, self._replay.last_action
        for side, panel in self._panels.items():
            state = replay.state(side)
            exploded = None
            if state.status is GameStatus.LOST:
                exploded = next(
                    past.action.position
                    for past in reversed(replay.record.actions[: replay.position])
                    if past.side is side
                )
            assert panel.board is not None
            panel.board.render_state(state, exploded=exploded)
            acted = entry is not None and entry.side is side
            panel.board.set_highlight(entry.action.position if entry and acted else None)
            panel.show_stats(
                replay.elapsed(side),
                replay.progress(side),
                state.remaining_mines,
                replay.action_count(side),
            )
        self._action_label.setText(self._describe())
        self._slider.setValue(replay.position)
        self._play_button.setText("暂停" if self._playing else "播放")
        at_start, at_end = replay.position == 0, replay.position == replay.length
        self._start_button.setEnabled(not at_start)
        self._back_button.setEnabled(not at_start)
        self._next_button.setEnabled(not at_end)
        self._end_button.setEnabled(not at_end)

    def _describe(self) -> str:
        replay, entry = self._replay, self._replay.last_action
        count = f"{replay.position}/{replay.length}"
        if entry is None:
            return f"{count}  开局"
        position = entry.action.position
        text = (
            f"{count}  {entry.elapsed:.2f} 秒  {side_name(entry.side, replay.record)}:"
            f"{ACTION_NAMES[entry.action.action_type]} {position.row + 1} 行 "
            f"{position.column + 1} 列"
        )
        if entry.guess:
            text += "(猜测)"
        if entry.status_after is GameStatus.LOST:
            text += " 踩雷"
        return text

    def _create_button(self, text: str, object_name: str) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName(object_name)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return button
