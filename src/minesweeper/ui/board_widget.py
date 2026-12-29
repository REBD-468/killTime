"""Visual Minesweeper board."""

from typing import ClassVar

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QGridLayout, QWidget

from minesweeper.core import CellState, GameStatus, Position, PublicCell, PublicGameState
from minesweeper.ui.cell_button import CellButton
from minesweeper.ui.themes import CLASSIC, Theme


class BoardWidget(QWidget):
    """Render a public game snapshot and emit player requests."""

    reveal_requested = Signal(Position)
    flag_requested = Signal(Position)
    chord_requested = Signal(Position)

    NUMBER_COLORS: ClassVar[dict[int, str]] = dict(CLASSIC.number_colors)
    CELL_SIZE = 28
    HIGHLIGHT_COLOR = "#ff8c00"

    def __init__(
        self, rows: int, columns: int, *, theme: Theme = CLASSIC, cell_size: int = CELL_SIZE
    ) -> None:
        super().__init__()
        self.setObjectName("board")
        self._rows = rows
        self._columns = columns
        self._cell_size = cell_size
        self._theme = theme
        self._last_state: PublicGameState | None = None
        self._last_exploded: Position | None = None
        self._highlighted: Position | None = None
        self._styles: dict[Position, str] = {}
        self._buttons: dict[Position, CellButton] = {}

        layout = QGridLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setHorizontalSpacing(0)
        layout.setVerticalSpacing(0)
        for row in range(rows):
            for column in range(columns):
                position = Position(row, column)
                button = CellButton(position, cell_size=cell_size)
                button.reveal_requested.connect(self.reveal_requested.emit)
                button.flag_requested.connect(self._handle_right_click)
                button.chord_requested.connect(self.chord_requested.emit)
                self._buttons[position] = button
                layout.addWidget(button, row, column)

        self.setFixedSize(
            columns * cell_size + 8,
            rows * cell_size + 8,
        )

    @property
    def rows(self) -> int:
        return self._rows

    @property
    def columns(self) -> int:
        return self._columns

    @property
    def cell_size(self) -> int:
        return self._cell_size

    def button_at(self, position: Position) -> CellButton:
        """Return the visual button for a board position."""
        return self._buttons[position]

    @property
    def highlighted(self) -> Position | None:
        return self._highlighted

    def set_highlight(self, position: Position | None) -> None:
        """Outline one cell, replacing the previous outline."""
        previous, self._highlighted = self._highlighted, position
        if self._last_state is None:
            return
        for changed in (previous, position):
            if changed is not None:
                self._render_cell(
                    self._last_state.cell_at(changed), self._last_state.status, self._last_exploded
                )

    def set_theme(self, theme: Theme) -> None:
        """Apply a theme and redraw the latest immutable snapshot."""
        self._theme = theme
        if self._last_state is not None:
            self.render_state(self._last_state, exploded=self._last_exploded)

    def render_state(self, state: PublicGameState, *, exploded: Position | None = None) -> None:
        """Render a full immutable snapshot."""
        if state.rows != self._rows or state.columns != self._columns:
            raise ValueError("snapshot dimensions do not match board widget")

        self._last_state = state
        self._last_exploded = exploded
        finished = state.status in {GameStatus.WON, GameStatus.LOST}
        for row in state.cells:
            for cell in row:
                self._render_cell(cell, state.status, exploded)
                self._buttons[cell.position].setEnabled(not finished)

    def _handle_right_click(self, position: Position) -> None:
        """Open the neighbors of a revealed number; otherwise toggle a flag."""
        if self._last_state is not None and self._last_state.cell_at(position).adjacent_mines:
            self.chord_requested.emit(position)
        else:
            self.flag_requested.emit(position)

    def _render_cell(
        self,
        cell: PublicCell,
        status: GameStatus,
        exploded: Position | None,
    ) -> None:
        button = self._buttons[cell.position]
        text = ""
        visual_state = "hidden"
        color = "#000000"

        if status is GameStatus.LOST and cell.terminal_has_mine is True:
            text = "✹"
            visual_state = "exploded" if cell.position == exploded else "mine"
        elif (
            status is GameStatus.LOST
            and cell.state is CellState.FLAGGED
            and cell.terminal_has_mine is False
        ):
            text = "✕"
            visual_state = "wrong-flag"
        elif cell.state is CellState.FLAGGED:
            text = "⚑"
            visual_state = "flagged"
            color = "#d00000"
        elif cell.state is CellState.REVEALED:
            visual_state = "revealed"
            if cell.adjacent_mines:
                text = str(cell.adjacent_mines)
                color = self._theme.number_colors[cell.adjacent_mines]

        button.setText(text)
        button.setProperty("cellState", visual_state)
        style = self._style_for(visual_state, color)
        if cell.position == self._highlighted:
            style += f"QPushButton {{ border: {self._scaled(3)}px solid {self.HIGHLIGHT_COLOR}; }}"
        # Re-parsing a style sheet is slow, so untouched cells keep theirs.
        if self._styles.get(cell.position) != style:
            self._styles[cell.position] = style
            button.setStyleSheet(style)

    def _scaled(self, pixels: int) -> int:
        """Convert a length designed for the standard cell size."""
        return max(1, round(pixels * self._cell_size / self.CELL_SIZE))

    def _style_for(self, visual_state: str, color: str) -> str:
        edge = self._scaled(3)
        common = f"font: bold {self._scaled(16)}px 'Consolas'; color: {color}; padding: 0;"
        if visual_state in {"revealed", "mine", "wrong-flag", "exploded"}:
            background = {
                "revealed": self._theme.revealed,
                "mine": self._theme.mine,
                "wrong-flag": self._theme.wrong_flag,
                "exploded": self._theme.exploded,
            }[visual_state]
            return (
                f"QPushButton {{ {common} background: {background}; "
                f"border: 1px solid {self._theme.dark_border}; }}"
            )
        return (
            f"QPushButton {{ {common} background: {self._theme.raised}; "
            f"border-top: {edge}px solid {self._theme.light_border}; "
            f"border-left: {edge}px solid {self._theme.light_border}; "
            f"border-right: {edge}px solid {self._theme.dark_border}; "
            f"border-bottom: {edge}px solid {self._theme.dark_border}; }}"
            f"QPushButton:disabled {{ color: {self._theme.counter_text}; }}"
        )
