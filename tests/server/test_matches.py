"""Match manager unit tests for fairness, reproducibility and ranking."""

from __future__ import annotations

import pytest

from minesweeper.core.difficulty import Difficulty
from minesweeper.core.game import GameStatus
from minesweeper.server.matches import MatchError, MatchManager, MatchStatus

from .conftest import FIXED_SEED, make_counter_clock, safe_reveal_order

DIFFICULTY = Difficulty(rows=6, columns=6, mines=5, name="test")


def new_manager() -> MatchManager:
    return MatchManager(clock=make_counter_clock(), seed_factory=lambda: FIXED_SEED)


def test_same_seed_and_start_produce_identical_boards() -> None:
    manager = new_manager()
    match = manager.create_match("alice", DIFFICULTY)
    manager.join(match.match_id, "bob")
    manager.start(match.match_id, "alice")

    board_alice = manager.player_board(match.match_id, "alice")
    board_bob = manager.player_board(match.match_id, "bob")
    assert board_alice == board_bob

    # A further identical action keeps the two boards identical.
    order = safe_reveal_order(DIFFICULTY, match.seed, match.start_position)
    target = order[0]
    manager.apply(match.match_id, "alice", "reveal", target.row, target.column)
    manager.apply(match.match_id, "bob", "reveal", target.row, target.column)
    assert manager.player_board(match.match_id, "alice") == manager.player_board(
        match.match_id, "bob"
    )


def test_start_reveals_shared_safe_cell() -> None:
    manager = new_manager()
    match = manager.create_match("alice", DIFFICULTY)
    manager.start(match.match_id, "alice")
    board = manager.player_board(match.match_id, "alice")
    assert board.status is GameStatus.ACTIVE
    assert board.revealed_safe_count >= 1


def test_join_rejected_after_start() -> None:
    manager = new_manager()
    match = manager.create_match("alice", DIFFICULTY)
    manager.start(match.match_id, "alice")
    with pytest.raises(MatchError) as info:
        manager.join(match.match_id, "late")
    assert info.value.code == "match_already_started"


def test_only_owner_can_start() -> None:
    manager = new_manager()
    match = manager.create_match("alice", DIFFICULTY)
    manager.join(match.match_id, "bob")
    with pytest.raises(MatchError) as info:
        manager.start(match.match_id, "bob")
    assert info.value.code == "not_owner"


def test_action_rejected_before_start() -> None:
    manager = new_manager()
    match = manager.create_match("alice", DIFFICULTY)
    with pytest.raises(MatchError) as info:
        manager.apply(match.match_id, "alice", "reveal", 0, 0)
    assert info.value.code == "match_not_running"


def test_winner_finishes_first_and_ranks_first() -> None:
    manager = new_manager()
    match = manager.create_match("alice", DIFFICULTY)
    manager.join(match.match_id, "bob")
    manager.start(match.match_id, "alice")

    order = safe_reveal_order(DIFFICULTY, match.seed, match.start_position)
    # Alice completes the whole board first.
    for position in order:
        manager.apply(match.match_id, "alice", "reveal", position.row, position.column)
    # Bob completes afterwards.
    for position in order:
        manager.apply(match.match_id, "bob", "reveal", position.row, position.column)

    ranking = manager.ranking(match.match_id)
    assert [entry.username for entry in ranking] == ["alice", "bob"]
    assert ranking[0].status is GameStatus.WON
    assert ranking[1].status is GameStatus.WON
    assert ranking[0].elapsed is not None and ranking[1].elapsed is not None
    assert ranking[0].elapsed <= ranking[1].elapsed


def test_match_finishes_when_all_players_terminal() -> None:
    manager = new_manager()
    match = manager.create_match("alice", DIFFICULTY)
    manager.start(match.match_id, "alice")
    order = safe_reveal_order(DIFFICULTY, match.seed, match.start_position)
    for position in order:
        manager.apply(match.match_id, "alice", "reveal", position.row, position.column)
    assert manager.get_match(match.match_id).status is MatchStatus.FINISHED


def test_terminal_game_rejects_further_actions() -> None:
    manager = new_manager()
    match = manager.create_match("alice", DIFFICULTY)
    manager.start(match.match_id, "alice")
    order = safe_reveal_order(DIFFICULTY, match.seed, match.start_position)
    for position in order:
        manager.apply(match.match_id, "alice", "reveal", position.row, position.column)
    # Match is FINISHED now, so new actions are rejected at the match gate.
    with pytest.raises(MatchError) as info:
        manager.apply(match.match_id, "alice", "reveal", 0, 0)
    assert info.value.code == "match_not_running"


def test_reset_restores_lobby_and_fresh_boards() -> None:
    manager = new_manager()
    match = manager.create_match("alice", DIFFICULTY)
    manager.start(match.match_id, "alice")
    manager.apply(
        match.match_id,
        "alice",
        "flag",
        0,
        0,
    )
    manager.reset(match.match_id, "alice")
    refreshed = manager.get_match(match.match_id)
    assert refreshed.status is MatchStatus.LOBBY
    board = manager.player_board(match.match_id, "alice")
    assert board.status is GameStatus.READY
    assert board.flag_count == 0


def test_invalid_action_type_rejected() -> None:
    manager = new_manager()
    match = manager.create_match("alice", DIFFICULTY)
    manager.start(match.match_id, "alice")
    with pytest.raises(MatchError) as info:
        manager.apply(match.match_id, "alice", "teleport", 0, 0)
    assert info.value.code == "invalid_action"
