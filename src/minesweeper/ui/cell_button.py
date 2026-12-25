"""Interactive board cell button."""

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QPushButton

from minesweeper.core import Position


class CellButton(QPushButton):
    """A fixed-size cell that reports mouse gestures with its position."""

    reveal_requested = Signal(Position)
    flag_requested = Signal(Position)
    chord_requested = Signal(Position)

    def __init__(self, position: Position, *, cell_size: int = 28) -> None:
        super().__init__()
        self.position = position
        self.setObjectName(f"cell-{position.row}-{position.column}")
        self.setFixedSize(cell_size, cell_size)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setProperty("cellState", "hidden")

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self.isEnabled() and self.rect().contains(event.position().toPoint()):
            if event.button() is Qt.MouseButton.LeftButton:
                self.reveal_requested.emit(self.position)
            elif event.button() is Qt.MouseButton.RightButton:
                self.flag_requested.emit(self.position)
        event.accept()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if self.isEnabled() and event.button() is Qt.MouseButton.LeftButton:
            self.chord_requested.emit(self.position)
        event.accept()

    def event(self, event: QEvent) -> bool:
        if event.type() is QEvent.Type.ContextMenu:
            event.accept()
            return True
        return super().event(event)
