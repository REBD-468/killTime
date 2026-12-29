from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QPushButton

from minesweeper.core import (
    BEGINNER,
    EXPERT,
    INTERMEDIATE,
    CellState,
    Difficulty,
    GameStatus,
    MinesweeperGame,
    Position,
)
from minesweeper.ui.main_window import MainWindow


def test_default_window_has_beginner_board_and_counters(application) -> None:
    window = MainWindow()

    assert window.difficulty == BEGINNER
    assert (window.board.rows, window.board.columns) == (9, 9)
    assert window.mine_counter_text == "010"
    assert window.time_counter_text == "000"
    assert window.face_text == "🙂"
    window.close()


def test_left_click_starts_game_and_timer_tick_updates_display(application) -> None:
    window = MainWindow(
        Difficulty(2, 2, 1),
        game_factory=lambda difficulty: MinesweeperGame(difficulty, seed=4),
    )
    button = window.board.button_at(Position(0, 0))
    window.show()

    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    window._tick_timer()

    assert window.game.status is GameStatus.ACTIVE
    assert window.timer_active
    assert window.time_counter_text == "001"
    window.close()


def test_right_click_toggles_flag_and_mine_counter(application) -> None:
    window = MainWindow()
    button = window.board.button_at(Position(0, 0))
    window.show()

    QTest.mouseClick(button, Qt.MouseButton.RightButton)
    assert window.mine_counter_text == "009"
    assert button.text() == "⚑"

    QTest.mouseClick(button, Qt.MouseButton.RightButton)
    assert window.mine_counter_text == "010"
    assert button.text() == ""
    window.close()


def test_reset_button_and_f2_restore_initial_state(application) -> None:
    window = MainWindow()
    window.show()
    QTest.mouseClick(window.board.button_at(Position(0, 0)), Qt.MouseButton.RightButton)
    window._tick_timer()

    reset_button = window.findChild(QPushButton, "resetButton")
    assert reset_button is not None
    QTest.mouseClick(reset_button, Qt.MouseButton.LeftButton)
    assert window.mine_counter_text == "010"
    assert window.time_counter_text == "000"

    QTest.mouseClick(window.board.button_at(Position(0, 1)), Qt.MouseButton.RightButton)
    QTest.keyClick(window, Qt.Key.Key_F2)
    application.processEvents()
    assert window.mine_counter_text == "010"
    assert window.game.status is GameStatus.READY
    window.close()


def test_switching_classic_difficulties_rebuilds_board(application) -> None:
    window = MainWindow()
    sizes: list[tuple[int, int]] = []

    for difficulty in (INTERMEDIATE, EXPERT, BEGINNER):
        window.select_difficulty(difficulty)
        sizes.append((window.width(), window.height()))
        assert (window.board.rows, window.board.columns) == (
            difficulty.rows,
            difficulty.columns,
        )
        assert window.mine_counter_text == f"{difficulty.mines:03d}"
        assert window.game.status is GameStatus.READY

    assert sizes[1][0] > sizes[0][0] > sizes[2][0]
    window.close()


def test_win_and_loss_update_face_and_lock_board(application) -> None:
    win_window = MainWindow(Difficulty(1, 2, 1))
    win_window.show()
    QTest.mouseClick(win_window.board.button_at(Position(0, 0)), Qt.MouseButton.LeftButton)
    assert win_window.game.status is GameStatus.WON
    assert win_window.face_text == "😎"
    assert not win_window.board.button_at(Position(0, 1)).isEnabled()
    win_window.close()

    loss_window = MainWindow(Difficulty(2, 2, 1))
    loss_window.show()
    QTest.mouseClick(loss_window.board.button_at(Position(0, 0)), Qt.MouseButton.LeftButton)
    mine = next(iter(loss_window.game._mine_positions))
    QTest.mouseClick(loss_window.board.button_at(mine), Qt.MouseButton.LeftButton)
    assert loss_window.game.status is GameStatus.LOST
    assert loss_window.face_text == "😵"
    assert loss_window.board.button_at(mine).property("cellState") == "exploded"
    loss_window.close()


def test_all_classic_difficulties_can_be_completed_through_ui(application) -> None:
    for difficulty in (BEGINNER, INTERMEDIATE, EXPERT):
        window = MainWindow(
            difficulty,
            game_factory=lambda selected: MinesweeperGame(selected, seed=20260803),
        )
        window.show()
        first = Position(difficulty.rows // 2, difficulty.columns // 2)
        QTest.mouseClick(window.board.button_at(first), Qt.MouseButton.LeftButton)

        for row in range(difficulty.rows):
            for column in range(difficulty.columns):
                position = Position(row, column)
                if position in window.game._mine_positions:
                    continue
                button = window.board.button_at(position)
                if button.isEnabled() and button.property("cellState") == "hidden":
                    QTest.mouseClick(button, Qt.MouseButton.LeftButton)

        assert window.game.status is GameStatus.WON
        assert window.face_text == "😎"
        window.close()


def test_right_clicking_a_number_opens_neighbors_only_when_flags_match(application) -> None:
    window = MainWindow(
        Difficulty(9, 9, 10), game_factory=lambda level: MinesweeperGame(level, seed=1)
    )
    window.set_sound_enabled(False)
    window._reveal(Position(4, 4))
    game = window.game

    def neighbors(position: Position) -> list[Position]:
        return list(game._neighbors(position))

    def hidden(positions: list[Position]) -> list[Position]:
        state = game.public_state()
        return [p for p in positions if state.cell_at(p).state is CellState.HIDDEN]

    number, mines = next(
        (cell.position, [p for p in around if p in game._mine_positions])
        for row in game.public_state().cells
        for cell in row
        if cell.adjacent_mines
        and (around := neighbors(cell.position))
        and len(hidden(around)) > cell.adjacent_mines
    )
    before = game.public_state()
    QTest.mouseClick(window.board.button_at(number), Qt.MouseButton.RightButton)
    assert game.public_state() == before

    for mine in mines:
        QTest.mouseClick(window.board.button_at(mine), Qt.MouseButton.RightButton)
    QTest.mouseClick(window.board.button_at(number), Qt.MouseButton.RightButton)
    assert hidden(neighbors(number)) == []
    assert game.status is not GameStatus.LOST
