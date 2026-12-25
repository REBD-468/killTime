"""Tests for the headless online client against the real ASGI app."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from minesweeper.client import ArenaClient, ArenaClientError, board_to_public_state
from minesweeper.core.difficulty import Difficulty
from minesweeper.core.models import GameStatus, Position

from .conftest import FIXED_SEED, safe_reveal_order

BOARD = Difficulty(rows=6, columns=6, mines=5, name="custom")
START = Position(3, 3)


def arena(client: TestClient) -> ArenaClient:
    return ArenaClient(base_url="http://testserver", client=client)


def test_full_online_flow_produces_authoritative_win(client: TestClient) -> None:
    alice = arena(client)
    bob = arena(client)
    alice.register("alice", "secret123")
    alice.login("alice", "secret123")
    bob.register("bob", "secret123")
    bob.login("bob", "secret123")

    snapshot = alice.create_match(BOARD.rows, BOARD.columns, BOARD.mines)
    match_id = snapshot["match_id"]
    assert bob.join(match_id)["player_count"] == 2
    assert alice.start(match_id)["status"] == "running"

    board = alice.get_board(match_id)
    state = board_to_public_state(board)
    assert state.rows == BOARD.rows and state.columns == BOARD.columns
    assert state.status is GameStatus.ACTIVE

    response: dict = {}
    for position in safe_reveal_order(BOARD, FIXED_SEED, START):
        response = alice.submit_action(match_id, "reveal", position.row, position.column)
    assert response["status_after"] == "won"

    ranking = alice.get_match(match_id)["ranking"]
    assert ranking[0]["username"] == "alice"
    assert ranking[0]["status"] == "won"


def test_board_roundtrip_matches_server(client: TestClient) -> None:
    alice = arena(client)
    alice.register("alice", "secret123")
    alice.login("alice", "secret123")
    match_id = alice.create_match(BOARD.rows, BOARD.columns, BOARD.mines)["match_id"]
    alice.start(match_id)
    board = alice.get_board(match_id)
    state = board_to_public_state(board)
    # Every served cell maps back to the reconstructed grid.
    for raw in board["cells"]:
        cell = state.cell_at(Position(raw["row"], raw["column"]))
        assert cell.state.name.lower() == raw["state"]
        assert cell.adjacent_mines == raw["adjacent_mines"]


def test_auth_calls_require_login(client: TestClient) -> None:
    alice = arena(client)
    with pytest.raises(ArenaClientError):
        alice.list_matches()


def test_login_failure_surfaces_server_detail(client: TestClient) -> None:
    alice = arena(client)
    with pytest.raises(ArenaClientError) as info:
        alice.login("ghost", "secret123")
    assert info.value.status_code == 401


def test_websocket_url_uses_token(client: TestClient) -> None:
    alice = arena(client)
    alice.register("alice", "secret123")
    token = alice.login("alice", "secret123")
    url = alice.websocket_url("abc123")
    assert url == f"ws://testserver/ws/matches/abc123?token={token}"
