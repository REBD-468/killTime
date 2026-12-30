"""Mouse input aimed at single cells of a board."""

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from minesweeper.core import Position
from minesweeper.ui.board_widget import BoardWidget

LEFT = Qt.MouseButton.LeftButton
RIGHT = Qt.MouseButton.RightButton


def click(board: BoardWidget, position: Position, button: Qt.MouseButton = LEFT) -> None:
    QTest.mouseClick(board, button, pos=board.cell_rect(position).center())
