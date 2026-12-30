import pytest

from minesweeper.battle import BattleConfig, BattleMatch, BattlePhase, BattleReason, Side
from minesweeper.core import (
    BEGINNER,
    Action,
    ActionType,
    Difficulty,
    Position,
)


class FakeClock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


def make_match(difficulty: Difficulty = BEGINNER, seed: int = 1) -> tuple[BattleMatch, FakeClock]:
    clock = FakeClock()
    return BattleMatch(BattleConfig(difficulty, seed, "普通", 1.0, 1.0), clock=clock), clock


def hidden_safe(match: BattleMatch, side: Side) -> list[Position]:
    game = match._games[side]
    return [
        cell.position
        for row in match.public_state(side).cells
        for cell in row
        if cell.adjacent_mines is None and cell.position not in game._mine_positions
    ]


def finish(match: BattleMatch, side: Side) -> None:
    while cells := hidden_safe(match, side):
        assert match.apply(side, Action(ActionType.REVEAL, cells[0])).accepted


def explode(match: BattleMatch, side: Side) -> None:
    mine = min(match._games[side]._mine_positions)
    assert match.apply(side, Action(ActionType.REVEAL, mine)).exploded == mine


def test_both_sides_start_identical_and_stay_independent() -> None:
    match, _ = make_match()
    match.begin()
    assert match.public_state(Side.PLAYER) == match.public_state(Side.AGENT)
    assert match._games[Side.PLAYER]._mine_positions == match._games[Side.AGENT]._mine_positions
    assert match.progress(Side.PLAYER) > 0

    untouched = match.public_state(Side.AGENT)
    match.apply(Side.PLAYER, Action(ActionType.REVEAL, hidden_safe(match, Side.PLAYER)[0]))
    assert match.public_state(Side.AGENT) == untouched
    assert match.public_state(Side.PLAYER) != untouched


def test_same_config_reproduces_the_same_start() -> None:
    first, _ = make_match(seed=9)
    second, _ = make_match(seed=9)
    first.begin()
    second.begin()
    assert first.public_state(Side.PLAYER) == second.public_state(Side.PLAYER)


@pytest.mark.parametrize("side", list(Side))
def test_first_to_finish_wins_after_the_tie_window(side: Side) -> None:
    match, clock = make_match()
    match.begin()
    clock.now += 12.5
    finish(match, side)
    assert match.phase is BattlePhase.RUNNING
    clock.now += BattleMatch.TIE_WINDOW * 2
    match.update()
    assert match.result.winner is side
    assert match.result.reason is BattleReason.COMPLETED
    assert match.elapsed(side) == match.elapsed(side.opponent) == pytest.approx(12.5)
    assert match.progress(side) == 1


def test_finishing_within_the_window_is_a_tie_and_later_is_not() -> None:
    match, clock = make_match()
    match.begin()
    clock.now += 5
    finish(match, Side.AGENT)
    clock.now += BattleMatch.TIE_WINDOW / 2
    finish(match, Side.PLAYER)
    assert match.result.reason is BattleReason.TIED and match.result.winner is None

    match, clock = make_match()
    match.begin()
    last = hidden_safe(match, Side.PLAYER)
    finish(match, Side.AGENT)
    clock.now += BattleMatch.TIE_WINDOW * 2
    # The late action settles the race even if nothing called update() in between.
    assert not match.apply(Side.PLAYER, Action(ActionType.REVEAL, last[0])).accepted
    assert match.result.winner is Side.AGENT


@pytest.mark.parametrize("side", list(Side))
def test_a_mine_loses_at_once(side: Side) -> None:
    match, clock = make_match()
    match.begin()
    clock.now += 3
    explode(match, side)
    assert match.phase is BattlePhase.FINISHED
    assert match.result.winner is side.opponent
    assert match.result.reason is BattleReason.EXPLODED
    clock.now += 10
    assert match.elapsed(Side.PLAYER) == pytest.approx(3)


def test_exploding_in_the_tie_window_still_loses() -> None:
    match, _ = make_match()
    match.begin()
    finish(match, Side.AGENT)
    explode(match, Side.PLAYER)
    assert match.result.winner is Side.AGENT


def test_pause_stops_the_clock_and_blocks_both_sides() -> None:
    match, clock = make_match()
    match.begin()
    clock.now += 2
    match.pause()
    clock.now += 60
    assert match.elapsed(Side.PLAYER) == pytest.approx(2)
    for side in Side:
        before = match.public_state(side)
        result = match.apply(side, Action(ActionType.REVEAL, hidden_safe(match, side)[0]))
        assert not result.accepted and result.reason == "battle_not_running"
        assert match.public_state(side) == before
    match.resume()
    clock.now += 1
    assert match.elapsed(Side.AGENT) == pytest.approx(3)


def test_surrender_and_void() -> None:
    match, _ = make_match()
    match.surrender(Side.PLAYER)
    assert match.phase is BattlePhase.READY
    match.begin()
    match.pause()
    match.surrender(Side.PLAYER)
    assert match.result.winner is Side.AGENT and match.result.counts

    match, _ = make_match()
    match.begin()
    match.void()
    assert match.result.winner is None and not match.result.counts
    match.surrender(Side.PLAYER)
    assert match.result.reason is BattleReason.AGENT_FAILED


def test_opening_that_solves_the_board_is_a_tie() -> None:
    match, _ = make_match(Difficulty(9, 9, 80))
    match.begin()
    assert match.result.reason is BattleReason.TIED


def test_starting_twice_is_an_error() -> None:
    match, _ = make_match()
    match.begin()
    with pytest.raises(RuntimeError):
        match.begin()
