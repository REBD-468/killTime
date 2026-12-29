from itertools import combinations, product
from random import Random
from time import perf_counter

import pytest
from boards import board

from minesweeper.ai import (
    ActionType,
    CancellationToken,
    EasyAgent,
    ExpertAgent,
    HardAgent,
    NormalAgent,
    ProbabilitySolver,
    deduce,
    local_risks,
    validate_action,
)
from minesweeper.ai.logic_agent import Deduction, neighbors_of
from minesweeper.core import (
    BEGINNER,
    EXPERT,
    Action,
    CellState,
    Difficulty,
    GameStatus,
    MinesweeperGame,
    Position,
    PublicGameState,
)


def solve(state: PublicGameState, known: Deduction | None = None, **options):
    solver = ProbabilitySolver(**options)
    return solver.analyze(state, known or Deduction(), CancellationToken())


def brute_force(state: PublicGameState) -> dict[Position, float]:
    """Enumerate every placement of the remaining mines."""
    cells = [cell for row in state.cells for cell in row]
    hidden = [cell.position for cell in cells if cell.state is CellState.HIDDEN]
    numbers = [cell for cell in cells if cell.adjacent_mines is not None]
    around = {n.position: {c.position for c in neighbors_of(state, n.position)} for n in numbers}
    flagged = {cell.position for cell in cells if cell.state is CellState.FLAGGED}
    hits, total = dict.fromkeys(hidden, 0), 0
    for layout in combinations(hidden, state.remaining_mines):
        mines = flagged.union(layout)
        if all(len(around[n.position] & mines) == n.adjacent_mines for n in numbers):
            total += 1
            for position in layout:
                hits[position] += 1
    return {position: count / total for position, count in hits.items()}


def test_known_probabilities() -> None:
    # One mine beside the 1, one more among the three cells it cannot see.
    result = solve(board(".1....", mines=2))
    assert result.exact
    assert result.probabilities[Position(0, 0)] == pytest.approx(1 / 2)
    assert result.probabilities[Position(0, 2)] == pytest.approx(1 / 2)
    assert result.probabilities[Position(0, 5)] == pytest.approx(1 / 3)


def test_one_two_one_pattern_is_solved_exactly() -> None:
    state = board("...", "121", "000", mines=2)
    risks = solve(state).probabilities
    assert [risks[Position(0, column)] for column in range(3)] == [1, 0, 1]
    assert not deduce(state).safe  # Single numbers cannot see it.


def test_total_mine_count_decides_cells_away_from_numbers() -> None:
    state = board(".1...", mines=1)
    risks = solve(state).probabilities
    assert risks[Position(0, 3)] == risks[Position(0, 4)] == 0
    decision = ExpertAgent().choose_action(state, CancellationToken())
    assert decision.action == Action(ActionType.REVEAL, Position(0, 3))
    assert decision.reason.startswith("约束求解")


@pytest.mark.parametrize("seed", range(60))
def test_exact_probabilities_match_brute_force(seed: int) -> None:
    random = Random(seed)
    difficulty = Difficulty(4, random.choice((4, 5)), random.randint(2, 5))
    game = MinesweeperGame(difficulty, seed=seed)
    game.apply_action(Action(ActionType.REVEAL, Position(random.randrange(4), 0)))
    for position in list(game._mine_positions)[: seed % 3]:
        game.apply_action(Action(ActionType.FLAG, position))
    for _ in range(3):
        safe = [
            Position(r, c)
            for r, c in product(range(difficulty.rows), range(difficulty.columns))
            if game._cell(Position(r, c)).state is CellState.HIDDEN
            and Position(r, c) not in game._mine_positions
        ]
        if game.status is GameStatus.WON or not safe:
            return
        state = game.public_state()
        expected = brute_force(state)
        result = solve(state)
        assert result.exact
        assert result.probabilities == pytest.approx(expected)

        known = deduce(state)
        partial = solve(state, known).probabilities
        assert partial == pytest.approx({cell: expected[cell] for cell in partial})
        assert all(0 <= risk <= 1 for risk in local_risks(state, known).values())
        game.apply_action(Action(ActionType.REVEAL, random.choice(safe)))


def test_independent_components_and_cache() -> None:
    solver, token = ProbabilitySolver(), CancellationToken()
    state = board(".1.0.1.", mines=2)
    first = solver.analyze(state, Deduction(), token)
    assert first.exact and set(first.probabilities.values()) == {0.5}
    assert first.states > 0
    again = solver.analyze(state, Deduction(), token)
    assert again.states == 0
    assert again.probabilities == first.probabilities


def test_contradictions_fall_back_to_bounded_estimates() -> None:
    for state in (board(".1...", mines=0), board("1.2", mines=1), board(".3...", mines=2)):
        result = solve(state)
        assert all(0 <= risk <= 1 for risk in result.probabilities.values())
        decision = ExpertAgent().choose_action(state, CancellationToken())
        assert decision.action is None or validate_action(state, decision.action) is None
    assert not solve(board(".1...", mines=0)).exact


def tangled_board(rows: int = 24, columns: int = 30) -> PublicGameState:
    """Isolated numbers scattered over a large board, forming one huge component."""
    random = Random(7)
    mines = set(random.sample(range(rows * columns), rows * columns // 5))
    lines = []
    for r in range(rows):
        line = ""
        for c in range(columns):
            if r % 2 or c % 2 or r * columns + c in mines:
                line += "."
                continue
            line += str(
                sum(
                    (r + dr) * columns + c + dc in mines
                    for dr, dc in product((-1, 0, 1), repeat=2)
                    if 0 <= r + dr < rows and 0 <= c + dc < columns
                )
            )
        lines.append(line)
    return board(*lines, mines=len(mines))


def test_large_component_respects_time_and_state_limits() -> None:
    state = tangled_board()
    known = deduce(state)
    solver, token = ProbabilitySolver(max_states=10**9), CancellationToken()
    started = perf_counter()
    result = solver.analyze(state, known, token, time_limit=0.2)
    assert perf_counter() - started < 1.5
    assert not result.exact
    assert all(0 <= risk <= 1 for risk in result.probabilities.values())

    limited = solve(state, known, max_states=50)
    assert not limited.exact and limited.states <= 1000


def test_solver_stops_when_cancelled() -> None:
    state = tangled_board()
    token = CancellationToken()
    token.cancel()
    started = perf_counter()
    result = ProbabilitySolver(max_states=10**9).analyze(state, Deduction(), token)
    assert perf_counter() - started < 1
    assert not result.exact


def test_guesses_take_the_lowest_risk() -> None:
    # The 1 makes its neighbors 50% risky; the far cells hold one mine in five.
    state = board(".1......", mines=2)
    for agent in (HardAgent(), ExpertAgent()):
        decision = agent.choose_action(state, CancellationToken())
        assert decision.action is not None
        assert decision.action.position.column >= 3
        assert decision.reason.startswith("猜测") and "20.0%" in decision.reason
        assert decision == agent.choose_action(state, CancellationToken())


@pytest.mark.parametrize("factory", [EasyAgent, NormalAgent, HardAgent, ExpertAgent])
@pytest.mark.parametrize("difficulty", [BEGINNER, EXPERT, Difficulty(1, 2, 1)])
def test_levels_play_legal_games_to_the_end(factory, difficulty: Difficulty) -> None:
    for seed in range(4):
        game = MinesweeperGame(difficulty, seed=seed)
        agent, token = factory(), CancellationToken()
        while game.status in {GameStatus.READY, GameStatus.ACTIVE}:
            state = game.public_state()
            decision = agent.choose_action(state, token)
            assert decision.action is not None
            assert validate_action(state, decision.action) is None
            assert game.apply_action(decision.action).accepted
            if game.status is GameStatus.LOST:
                assert decision.reason.startswith("猜测")


def test_expert_is_stronger_than_easy() -> None:
    def wins(factory) -> int:
        total = 0
        for seed in range(40):
            game = MinesweeperGame(BEGINNER, seed=seed)
            agent = factory(seed)
            while game.status in {GameStatus.READY, GameStatus.ACTIVE}:
                decision = agent.choose_action(game.public_state(), CancellationToken())
                game.apply_action(decision.action)
            total += game.status is GameStatus.WON
        return total

    assert wins(lambda seed: ExpertAgent()) > wins(EasyAgent)
