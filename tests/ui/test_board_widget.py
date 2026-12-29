from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from minesweeper.core import CellState, GameStatus, Position, PublicCell, PublicGameState
from minesweeper.ui.board_widget import BoardWidget


def make_state(
    cells: tuple[tuple[PublicCell, ...], ...],
    *,
    status: GameStatus = GameStatus.ACTIVE,
) -> PublicGameState:
    return PublicGameState(
        rows=len(cells),
        columns=len(cells[0]),
        mine_count=1,
        remaining_mines=1,
        flag_count=0,
        revealed_safe_count=0,
        status=status,
        initialized=True,
        cells=cells,
    )


def test_board_renders_hidden_flagged_empty_and_number_cells(application) -> None:
    board = BoardWidget(2, 2)
    cells = (
        (
            PublicCell(Position(0, 0), CellState.HIDDEN, None),
            PublicCell(Position(0, 1), CellState.FLAGGED, None),
        ),
        (
            PublicCell(Position(1, 0), CellState.REVEALED, 0),
            PublicCell(Position(1, 1), CellState.REVEALED, 3),
        ),
    )

    board.render_state(make_state(cells))

    assert board.button_at(Position(0, 0)).text() == ""
    assert board.button_at(Position(0, 0)).property("cellState") == "hidden"
    assert board.button_at(Position(0, 1)).text() == "⚑"
    assert board.button_at(Position(0, 1)).property("cellState") == "flagged"
    assert board.button_at(Position(1, 0)).text() == ""
    assert board.button_at(Position(1, 0)).property("cellState") == "revealed"
    number = board.button_at(Position(1, 1))
    assert number.text() == "3"
    assert BoardWidget.NUMBER_COLORS[3] in number.styleSheet()


def test_lost_board_shows_mines_explosion_and_wrong_flag(application) -> None:
    exploded = Position(0, 0)
    cells = (
        (
            PublicCell(exploded, CellState.REVEALED, None, True),
            PublicCell(Position(0, 1), CellState.HIDDEN, None, True),
        ),
        (
            PublicCell(Position(1, 0), CellState.FLAGGED, None, False),
            PublicCell(Position(1, 1), CellState.REVEALED, 1, False),
        ),
    )
    board = BoardWidget(2, 2)

    board.render_state(make_state(cells, status=GameStatus.LOST), exploded=exploded)

    assert board.button_at(exploded).property("cellState") == "exploded"
    assert board.button_at(Position(0, 1)).property("cellState") == "mine"
    wrong_flag = board.button_at(Position(1, 0))
    assert wrong_flag.property("cellState") == "wrong-flag"
    assert wrong_flag.text() == "✕"
    assert all(not board.button_at(cell.position).isEnabled() for row in cells for cell in row)


def test_board_rejects_snapshot_with_different_dimensions(application) -> None:
    board = BoardWidget(2, 2)
    cells = ((PublicCell(Position(0, 0), CellState.HIDDEN, None),),)

    try:
        board.render_state(make_state(cells))
    except ValueError as error:
        assert "dimensions" in str(error)
    else:
        raise AssertionError("dimension mismatch was not rejected")


def test_right_click_chords_numbers_and_flags_other_cells(application) -> None:
    board = BoardWidget(1, 4)
    cells = (
        (
            PublicCell(Position(0, 0), CellState.HIDDEN, None),
            PublicCell(Position(0, 1), CellState.FLAGGED, None),
            PublicCell(Position(0, 2), CellState.REVEALED, 1),
            PublicCell(Position(0, 3), CellState.HIDDEN, None),
        ),
    )
    flags: list[Position] = []
    chords: list[Position] = []
    board.flag_requested.connect(flags.append)
    board.chord_requested.connect(chords.append)
    QTest.mouseClick(board.button_at(Position(0, 3)), Qt.MouseButton.RightButton)
    board.render_state(make_state(cells))

    for column in range(3):
        QTest.mouseClick(board.button_at(Position(0, column)), Qt.MouseButton.RightButton)

    assert flags == [Position(0, 3), Position(0, 0), Position(0, 1)]
    assert chords == [Position(0, 2)]
