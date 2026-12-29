import pytest
from boards import board

from minesweeper.ai import (
    Action,
    ActionType,
    CancellationToken,
    LogicAgent,
    deduce,
    validate_action,
)
from minesweeper.core import (
    BEGINNER,
    EXPERT,
    INTERMEDIATE,
    Difficulty,
    GameStatus,
    MinesweeperGame,
    Position,
)


def positions(*pairs: tuple[int, int]) -> set[Position]:
    return {Position(row, column) for row, column in pairs}


def test_satisfied_number_makes_other_neighbors_safe() -> None:
    result = deduce(board("F..", ".1.", "..."))
    assert set(result.safe) == positions((0, 1), (0, 2), (1, 0), (1, 2), (2, 0), (2, 1), (2, 2))
    assert not result.mines
    assert result.safe[Position(0, 1)] == "安全规则:2 行 2 列的 1 已找齐雷"


def test_number_equal_to_unknown_cells_makes_them_mines() -> None:
    result = deduce(board("000", "121", ".0."))
    assert set(result.mines) == positions((2, 0), (2, 2))
    assert not result.safe
    assert result.mines[Position(2, 0)].startswith("地雷规则:")


def test_deductions_chain_without_placing_flags() -> None:
    # The corner 1 proves (0, 1) is a mine, which satisfies the 1 at (0, 2) and frees (0, 3).
    result = deduce(board("1.1.", "1111"))
    assert set(result.mines) == positions((0, 1))
    assert set(result.safe) == positions((0, 3))


@pytest.mark.parametrize(
    ("rows", "mines"),
    [
        (("1.", "11"), {(0, 1)}),
        ((".1", "11"), {(0, 0)}),
        (("11", "1."), {(1, 1)}),
        (("1.1",), {(0, 1)}),
        (("1", ".", "1"), {(1, 0)}),
    ],
)
def test_corner_and_edge_positions(rows: tuple[str, ...], mines: set[tuple[int, int]]) -> None:
    assert set(deduce(board(*rows)).mines) == positions(*mines)


def test_ambiguous_and_contradictory_boards_yield_nothing() -> None:
    for rows in ((".1.",), ("F1F", "..."), ("3.",)):
        result = deduce(board(*rows))
        assert not result.safe and not result.mines


def test_agent_prefers_safe_reveals_over_flags_then_asks_for_a_guess() -> None:
    agent, token = LogicAgent(), CancellationToken()

    both = agent.choose_action(board("1.1.", "1111"), token)
    assert both.action == Action(ActionType.REVEAL, Position(0, 3))
    only_mine = agent.choose_action(board("1.10", "1110"), token)
    assert only_mine.action == Action(ActionType.FLAG, Position(0, 1))
    stuck = agent.choose_action(board(".1."), token)
    assert stuck.action is None and stuck.needs_guess and stuck.reason


def test_cancelled_deduction_stops_early() -> None:
    token = CancellationToken()
    token.cancel()
    assert not deduce(board("1.", "11"), token).mines


@pytest.mark.parametrize("difficulty", [BEGINNER, INTERMEDIATE, EXPERT, Difficulty(1, 2, 1)])
@pytest.mark.parametrize("seed", range(15))
def test_agent_is_always_right_and_never_repeats_an_action(
    difficulty: Difficulty, seed: int
) -> None:
    game = MinesweeperGame(difficulty, seed=seed)
    agent, token = LogicAgent(), CancellationToken()
    played: set[Action] = set()
    while game.status is not GameStatus.WON:
        state = game.public_state()
        decision = agent.choose_action(state, token)
        if decision.action is None:
            assert decision.needs_guess
            remaining = deduce(state)
            assert not remaining.safe and not remaining.mines
            break
        action = decision.action
        assert decision.reason
        assert action not in played
        assert validate_action(state, action) is None
        assert game.apply_action(action).accepted
        assert game.status is not GameStatus.LOST
        if action.action_type is ActionType.FLAG:
            assert action.position in game._mine_positions
        played.add(action)
