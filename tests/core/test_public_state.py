from dataclasses import FrozenInstanceError

import pytest

from minesweeper.core import (
    Action,
    ActionType,
    CellState,
    Difficulty,
    MinesweeperGame,
    Position,
)


def test_ready_snapshot_contains_only_hidden_public_information() -> None:
    game = MinesweeperGame(Difficulty(3, 4, 2), seed=1)
    state = game.public_state()

    assert (state.rows, state.columns, state.mine_count) == (3, 4, 2)
    assert state.remaining_mines == 2
    assert not state.initialized
    assert all(
        cell.state is CellState.HIDDEN and cell.adjacent_mines is None
        for row in state.cells
        for cell in row
    )
    assert not hasattr(state.cells[0][0], "has_mine")
    assert all(cell.terminal_has_mine is None for row in state.cells for cell in row)


def test_snapshot_reveals_numbers_only_for_revealed_safe_cells(configured_game) -> None:
    mine = Position(1, 1)
    safe = Position(0, 0)
    game = configured_game(rows=2, columns=2, mines={mine})
    game.apply_action(Action(ActionType.REVEAL, safe))
    game.apply_action(Action(ActionType.FLAG, mine))

    state = game.public_state()

    assert state.cell_at(safe).adjacent_mines == 1
    assert state.cell_at(mine).state is CellState.FLAGGED
    assert state.cell_at(mine).adjacent_mines is None
    assert state.flag_count == 1
    assert state.remaining_mines == 0


def test_mine_truth_is_available_only_after_loss(configured_game) -> None:
    mine = Position(1, 1)
    game = configured_game(rows=2, columns=2, mines={mine})

    active_state = game.public_state()
    assert all(cell.terminal_has_mine is None for row in active_state.cells for cell in row)

    game.apply_action(Action(ActionType.REVEAL, mine))
    lost_state = game.public_state()

    assert lost_state.cell_at(mine).terminal_has_mine is True
    assert lost_state.cell_at(Position(0, 0)).terminal_has_mine is False


def test_public_snapshot_and_cells_are_immutable() -> None:
    state = MinesweeperGame(Difficulty(2, 2, 1), seed=1).public_state()

    with pytest.raises(FrozenInstanceError):
        state.status = state.status  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        state.cells[0][0].adjacent_mines = 8  # type: ignore[misc]


def test_public_state_rejects_out_of_bounds_lookup() -> None:
    state = MinesweeperGame(Difficulty(2, 2, 1), seed=1).public_state()

    with pytest.raises(IndexError, match="out of bounds"):
        state.cell_at(Position(2, 0))
