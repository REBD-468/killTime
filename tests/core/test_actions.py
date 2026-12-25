import pytest

from minesweeper.core import (
    Action,
    ActionType,
    CellState,
    Difficulty,
    GameStatus,
    MinesweeperGame,
    Position,
)


def apply(game: MinesweeperGame, action_type: ActionType, position: Position):
    return game.apply_action(Action(action_type, position))


def test_flag_and_unflag_update_state_and_counter() -> None:
    game = MinesweeperGame(Difficulty(3, 3, 1), seed=1)
    target = Position(0, 0)

    flagged = apply(game, ActionType.FLAG, target)
    assert flagged.accepted
    assert game.public_state().cell_at(target).state is CellState.FLAGGED
    assert game.flag_count == 1
    assert game.remaining_mines == 0

    unflagged = apply(game, ActionType.UNFLAG, target)
    assert unflagged.accepted
    assert game.public_state().cell_at(target).state is CellState.HIDDEN
    assert game.flag_count == 0
    assert game.remaining_mines == 1


def test_reveal_rejects_flagged_cell_without_initializing_board() -> None:
    game = MinesweeperGame(Difficulty(3, 3, 1), seed=1)
    target = Position(0, 0)
    apply(game, ActionType.FLAG, target)

    result = apply(game, ActionType.REVEAL, target)

    assert not result.accepted
    assert result.reason == "cell_flagged"
    assert not game.initialized


def test_zero_region_uses_flood_fill_and_respects_flags(configured_game) -> None:
    game = configured_game(rows=4, columns=4, mines={Position(3, 3)})
    flagged_safe_cell = Position(0, 1)
    apply(game, ActionType.FLAG, flagged_safe_cell)

    result = apply(game, ActionType.REVEAL, Position(0, 0))

    assert result.accepted
    assert game.public_state().cell_at(flagged_safe_cell).state is CellState.FLAGGED
    assert flagged_safe_cell not in result.changed
    assert game.revealed_safe_count == 14
    assert game.status is GameStatus.ACTIVE


def test_revealing_same_cell_twice_is_rejected(configured_game) -> None:
    game = configured_game(rows=2, columns=2, mines={Position(1, 1)})
    target = Position(0, 0)
    assert apply(game, ActionType.REVEAL, target).accepted

    result = apply(game, ActionType.REVEAL, target)

    assert not result.accepted
    assert result.reason == "cell_already_revealed"


def test_invalid_flag_transitions_are_rejected(configured_game) -> None:
    game = configured_game(rows=2, columns=2, mines={Position(1, 1)})
    target = Position(0, 0)
    apply(game, ActionType.FLAG, target)

    duplicate = apply(game, ActionType.FLAG, target)
    assert not duplicate.accepted
    assert duplicate.reason == "cell_already_flagged"

    other = Position(0, 1)
    missing = apply(game, ActionType.UNFLAG, other)
    assert not missing.accepted
    assert missing.reason == "cell_not_flagged"

    apply(game, ActionType.UNFLAG, target)
    apply(game, ActionType.REVEAL, target)
    revealed = apply(game, ActionType.FLAG, target)
    assert not revealed.accepted
    assert revealed.reason == "cell_already_revealed"


@pytest.mark.parametrize("action_type", list(ActionType))
def test_out_of_bounds_action_is_rejected(action_type: ActionType) -> None:
    game = MinesweeperGame(Difficulty(3, 3, 1), seed=1)

    result = apply(game, action_type, Position(-1, 0))

    assert not result.accepted
    assert result.reason == "position_out_of_bounds"
    assert result.changed == ()


def test_chord_rejects_unrevealed_and_zero_cells(configured_game) -> None:
    game = configured_game(rows=4, columns=4, mines={Position(3, 3)})

    hidden = apply(game, ActionType.CHORD, Position(0, 0))
    assert not hidden.accepted
    assert hidden.reason == "cell_not_revealed"

    apply(game, ActionType.FLAG, Position(0, 1))
    apply(game, ActionType.REVEAL, Position(0, 0))
    zero = apply(game, ActionType.CHORD, Position(0, 0))
    assert not zero.accepted
    assert zero.reason == "cell_has_no_adjacent_mines"
