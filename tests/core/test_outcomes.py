from minesweeper.core import (
    Action,
    ActionType,
    CellState,
    GameStatus,
    Position,
)


def apply(game, action_type: ActionType, position: Position):
    return game.apply_action(Action(action_type, position))


def test_revealing_mine_loses_and_locks_game(configured_game) -> None:
    mine = Position(1, 1)
    game = configured_game(rows=3, columns=3, mines={mine})

    result = apply(game, ActionType.REVEAL, mine)

    assert result.accepted
    assert result.exploded == mine
    assert result.status_after is GameStatus.LOST
    assert game.public_state().cell_at(mine).state is CellState.REVEALED

    locked = apply(game, ActionType.FLAG, Position(0, 0))
    assert not locked.accepted
    assert locked.reason == "game_finished"


def test_revealing_all_safe_cells_wins(configured_game) -> None:
    game = configured_game(rows=2, columns=2, mines={Position(1, 1)})

    for position in (Position(0, 0), Position(0, 1), Position(1, 0)):
        result = apply(game, ActionType.REVEAL, position)
        assert result.accepted

    assert game.status is GameStatus.WON
    locked = apply(game, ActionType.REVEAL, Position(1, 1))
    assert not locked.accepted
    assert locked.reason == "game_finished"


def test_zero_mine_board_wins_on_first_reveal() -> None:
    from minesweeper.core import Difficulty, MinesweeperGame

    game = MinesweeperGame(Difficulty(2, 2, 0), seed=1)
    result = apply(game, ActionType.REVEAL, Position(0, 0))

    assert result.accepted
    assert result.status_before is GameStatus.READY
    assert result.status_after is GameStatus.WON
    assert len(result.changed) == 4


def test_chord_reveals_hidden_neighbors_when_flags_match(configured_game) -> None:
    mine = Position(0, 0)
    number = Position(1, 1)
    game = configured_game(rows=3, columns=3, mines={mine})
    apply(game, ActionType.REVEAL, number)
    apply(game, ActionType.FLAG, mine)

    result = apply(game, ActionType.CHORD, number)

    assert result.accepted
    assert result.exploded is None
    assert game.status is GameStatus.WON
    assert mine not in result.changed


def test_chord_requires_matching_flag_count(configured_game) -> None:
    number = Position(1, 1)
    game = configured_game(rows=3, columns=3, mines={Position(0, 0)})
    apply(game, ActionType.REVEAL, number)

    result = apply(game, ActionType.CHORD, number)

    assert not result.accepted
    assert result.reason == "adjacent_flags_do_not_match"


def test_chord_with_wrong_flag_can_explode(configured_game) -> None:
    mine = Position(0, 0)
    number = Position(1, 1)
    wrong_flag = Position(0, 1)
    game = configured_game(rows=3, columns=3, mines={mine})
    apply(game, ActionType.REVEAL, number)
    apply(game, ActionType.FLAG, wrong_flag)

    result = apply(game, ActionType.CHORD, number)

    assert result.accepted
    assert result.exploded == mine
    assert game.status is GameStatus.LOST


def test_chord_rejects_when_no_hidden_neighbors_remain(configured_game) -> None:
    mines = {Position(0, 0), Position(0, 2), Position(2, 0), Position(2, 2)}
    number = Position(1, 1)
    game = configured_game(rows=4, columns=4, mines=mines)
    apply(game, ActionType.REVEAL, number)
    for mine in mines:
        apply(game, ActionType.FLAG, mine)
    for safe_neighbor in (
        Position(0, 1),
        Position(1, 0),
        Position(1, 2),
        Position(2, 1),
    ):
        apply(game, ActionType.REVEAL, safe_neighbor)

    result = apply(game, ActionType.CHORD, number)

    assert not result.accepted
    assert result.reason == "no_hidden_neighbors"
