"""Board with its clock and progress, as shown in battles and replays."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QStackedLayout,
    QVBoxLayout,
    QWidget,
)

from minesweeper.ui.board_widget import BoardWidget
from minesweeper.ui.themes import CLASSIC, Theme


def window_style(theme: Theme) -> str:
    """Style the common controls of the secondary windows."""
    disabled = theme.dark_border if theme.name == CLASSIC.name else theme.light_border
    return (
        f"#windowPanel {{ background: {theme.panel}; }}"
        f"QLabel {{ color: {theme.text}; }}"
        f"QPushButton, QComboBox {{ background: {theme.raised}; color: {theme.text}; "
        f"border: 1px solid {theme.dark_border}; padding: 4px 8px; }}"
        f"QPushButton:disabled, QComboBox:disabled {{ color: {disabled}; }}"
        f"QComboBox QAbstractItemView {{ background: {theme.raised}; color: {theme.text}; }}"
        f"QProgressBar {{ color: {theme.text}; background: {theme.revealed}; "
        f"border: 1px solid {theme.dark_border}; text-align: center; }}"
        f"QProgressBar::chunk {{ background: {theme.accent}; }}"
    )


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
        layout.addWidget(self._container, 1)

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
