from minesweeper.core import Action, ActionType, Difficulty, MinesweeperGame, Position


def reveal(game: MinesweeperGame, position: Position) -> None:
    result = game.apply_action(Action(ActionType.REVEAL, position))
    assert result.accepted


def test_mines_are_delayed_until_first_reveal() -> None:
    game = MinesweeperGame(Difficulty(9, 9, 10), seed=42)
    assert not game.initialized
    assert not game._mine_positions

    reveal(game, Position(4, 4))

    assert game.initialized
    assert len(game._mine_positions) == 10


def test_first_reveal_and_neighbors_are_safe_when_space_allows() -> None:
    game = MinesweeperGame(Difficulty(9, 9, 10), seed=42)
    first = Position(4, 4)
    reveal(game, first)

    protected = {first, *game._neighbors(first)}
    assert protected.isdisjoint(game._mine_positions)


def test_small_dense_board_falls_back_to_protecting_first_cell() -> None:
    game = MinesweeperGame(Difficulty(2, 2, 3), seed=7)
    first = Position(0, 0)
    reveal(game, first)

    assert first not in game._mine_positions
    assert len(game._mine_positions) == 3


def test_same_seed_and_first_reveal_generate_same_board() -> None:
    first = Position(4, 4)
    first_game = MinesweeperGame(Difficulty(9, 9, 10), seed=12345)
    second_game = MinesweeperGame(Difficulty(9, 9, 10), seed=12345)

    reveal(first_game, first)
    reveal(second_game, first)

    assert first_game._mine_positions == second_game._mine_positions


def test_game_does_not_change_global_random_state() -> None:
    import random

    random.seed(99)
    expected = random.random()
    random.seed(99)

    game = MinesweeperGame(Difficulty(9, 9, 10), seed=123)
    reveal(game, Position(4, 4))

    assert random.random() == expected


def test_adjacent_counts_are_correct_for_corner_edge_and_interior(configured_game) -> None:
    game = configured_game(
        rows=4,
        columns=4,
        mines={Position(0, 0), Position(1, 2), Position(3, 3)},
    )

    assert game._cell(Position(0, 1)).adjacent_mines == 2
    assert game._cell(Position(2, 3)).adjacent_mines == 2
    assert game._cell(Position(2, 1)).adjacent_mines == 1
    assert game._cell(Position(3, 0)).adjacent_mines == 0
