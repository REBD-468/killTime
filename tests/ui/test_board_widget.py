from cells import LEFT, RIGHT, click
from PySide6.QtCore import QEvent, QObject, QPoint
from PySide6.QtGui import QPaintEvent
from PySide6.QtTest import QTest

from minesweeper.core import CellState, GameStatus, Position, PublicCell, PublicGameState
from minesweeper.ui.board_widget import BoardWidget
from minesweeper.ui.themes import CLASSIC, DARK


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

    assert board.cell_text(Position(0, 0)) == ""
    assert board.cell_state(Position(0, 0)) == "hidden"
    assert board.cell_text(Position(0, 1)) == ""
    assert board.cell_state(Position(0, 1)) == "flagged"
    assert board.cell_text(Position(1, 0)) == ""
    assert board.cell_state(Position(1, 0)) == "revealed"
    assert board.cell_text(Position(1, 1)) == "3"
    assert board.cell_color(Position(1, 1)) == CLASSIC.number_colors[3]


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

    assert board.cell_state(exploded) == "exploded"
    assert board.cell_state(Position(0, 1)) == "mine"
    assert board.cell_state(Position(1, 0)) == "wrong-flag"
    assert not board.accepts_input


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
    click(board, Position(0, 3), RIGHT)
    board.render_state(make_state(cells))

    for column in range(3):
        click(board, Position(0, column), RIGHT)

    assert flags == [Position(0, 3), Position(0, 0), Position(0, 1)]
    assert chords == [Position(0, 2)]


def number_board() -> tuple[BoardWidget, dict[str, list[Position]]]:
    """Three hidden cells and a 1."""
    board = BoardWidget(1, 4)
    cells = tuple(PublicCell(Position(0, c), CellState.HIDDEN, None) for c in range(3))
    number = PublicCell(Position(0, 3), CellState.REVEALED, 1)
    board.render_state(make_state(((*cells, number),)))
    sent: dict[str, list[Position]] = {"reveal": [], "flag": [], "chord": []}
    board.reveal_requested.connect(sent["reveal"].append)
    board.flag_requested.connect(sent["flag"].append)
    board.chord_requested.connect(sent["chord"].append)
    board.show()
    return board, sent


def test_press_is_shown_at_once_and_reveals_on_release(application) -> None:
    board, sent = number_board()
    cell = Position(0, 0)
    before = board.grab().toImage()
    QTest.mousePress(board, LEFT, pos=board.cell_rect(cell).center())
    assert board.grab().toImage() != before
    assert sent["reveal"] == []
    QTest.mouseRelease(board, LEFT, pos=board.cell_rect(cell).center())
    assert board.grab().toImage() == before
    assert sent["reveal"] == [cell]


def test_sliding_between_cells_does_not_lose_the_click(application) -> None:
    board, sent = number_board()
    QTest.mousePress(board, LEFT, pos=board.cell_rect(Position(0, 0)).center())
    QTest.mouseMove(board, board.cell_rect(Position(0, 1)).center())
    QTest.mouseRelease(board, LEFT, pos=board.cell_rect(Position(0, 1)).center())
    assert sent["reveal"] == [Position(0, 1)]

    QTest.mousePress(board, LEFT, pos=board.cell_rect(Position(0, 0)).center())
    QTest.mouseRelease(board, LEFT, pos=QPoint(-20, -20))
    assert sent["reveal"] == [Position(0, 1)]


def test_flags_react_to_the_press_and_fast_clicks_all_count(application) -> None:
    board, sent = number_board()
    center = board.cell_rect(Position(0, 0)).center()
    QTest.mousePress(board, RIGHT, pos=center)
    assert sent["flag"] == [Position(0, 0)]
    QTest.mouseRelease(board, RIGHT, pos=center)
    QTest.mouseDClick(board, RIGHT, pos=center)  # Qt reports a fast second press like this.
    assert len(sent["flag"]) == 2
    hidden = board.cell_rect(Position(0, 1)).center()
    click(board, Position(0, 1))
    QTest.mouseDClick(board, LEFT, pos=hidden)
    QTest.mouseRelease(board, LEFT, pos=hidden)
    assert sent["reveal"] == [Position(0, 1)] * 2


def test_double_click_chords_numbers(application) -> None:
    board, sent = number_board()
    QTest.mouseDClick(board, LEFT, pos=board.cell_rect(Position(0, 3)).center())
    assert sent["chord"] == [Position(0, 3)]


def test_finished_board_ignores_the_mouse(application) -> None:
    board = BoardWidget(1, 1)
    cell = PublicCell(Position(0, 0), CellState.HIDDEN, None, True)
    board.render_state(make_state(((cell,),), status=GameStatus.LOST))
    sent: list[Position] = []
    for signal in (board.reveal_requested, board.flag_requested, board.chord_requested):
        signal.connect(sent.append)
    click(board, Position(0, 0))
    click(board, Position(0, 0), RIGHT)
    assert sent == []


def test_cells_scale_with_the_widget_and_stay_clickable(application) -> None:
    board = BoardWidget(3, 5)
    assert board.cell_size == BoardWidget.CELL_SIZE
    for width, height, expected in ((508, 400, 100), (1000, 158, 50), (69, 44, 12)):
        board.resize(width, height)
        assert board.cell_size == expected
        for row in range(3):
            for column in range(5):
                rect = board.cell_rect(Position(row, column))
                assert board.rect().contains(rect)
                assert board.position_at(rect.topLeft()) == Position(row, column)
                assert board.position_at(rect.bottomRight()) == Position(row, column)
    assert board.position_at(QPoint(0, 0)) is None


class PaintWatcher(QObject):
    def __init__(self) -> None:
        super().__init__()
        self.areas: list[int] = []

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if isinstance(event, QPaintEvent):
            self.areas.append(sum(r.width() * r.height() for r in event.region()))
        return False


def test_only_changed_cells_are_repainted(application) -> None:
    board = BoardWidget(16, 30)

    def state(flagged: bool) -> PublicGameState:
        return make_state(
            tuple(
                tuple(
                    PublicCell(
                        Position(r, c),
                        CellState.FLAGGED if flagged and r == c == 5 else CellState.HIDDEN,
                        None,
                    )
                    for c in range(30)
                )
                for r in range(16)
            )
        )

    board.render_state(state(False))
    board.show()
    QTest.qWait(50)
    watcher = PaintWatcher()
    board.installEventFilter(watcher)
    board.render_state(state(False))
    QTest.qWait(30)
    assert watcher.areas == []
    board.render_state(state(True))
    QTest.qWait(30)
    assert sum(watcher.areas) == BoardWidget.CELL_SIZE**2


def test_every_look_can_be_painted_in_both_themes(application) -> None:
    cells = (
        (
            PublicCell(Position(0, 0), CellState.REVEALED, None, True),
            PublicCell(Position(0, 1), CellState.HIDDEN, None, True),
            PublicCell(Position(0, 2), CellState.FLAGGED, None, False),
            PublicCell(Position(0, 3), CellState.REVEALED, 8, False),
        ),
    )
    images = []
    for theme in (CLASSIC, DARK):
        board = BoardWidget(1, 4, theme=theme)
        board.render_state(make_state(cells, status=GameStatus.LOST), exploded=Position(0, 0))
        board.set_highlight(Position(0, 3))
        images.append(board.grab().toImage())
    assert images[0] != images[1]
