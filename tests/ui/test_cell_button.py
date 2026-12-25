from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from minesweeper.core import Position
from minesweeper.ui.cell_button import CellButton


def test_cell_button_emits_left_and_right_requests(application) -> None:
    position = Position(2, 3)
    button = CellButton(position)
    reveals: list[Position] = []
    flags: list[Position] = []
    button.reveal_requested.connect(reveals.append)
    button.flag_requested.connect(flags.append)
    button.show()

    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    QTest.mouseClick(button, Qt.MouseButton.RightButton)

    assert reveals == [position]
    assert flags == [position]
    assert button.objectName() == "cell-2-3"


def test_cell_button_emits_chord_on_left_double_click(application) -> None:
    position = Position(1, 1)
    button = CellButton(position)
    chords: list[Position] = []
    button.chord_requested.connect(chords.append)
    button.show()

    QTest.mouseDClick(button, Qt.MouseButton.LeftButton)

    assert chords == [position]
