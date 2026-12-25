"""HTTP + WebSocket integration tests via FastAPI TestClient."""

from __future__ import annotations

from fastapi.testclient import TestClient

from minesweeper.core.difficulty import Difficulty
from minesweeper.core.models import Position

from .conftest import FIXED_SEED, auth_token, headers, safe_reveal_order

BOARD = {"rows": 6, "columns": 6, "mines": 5, "name": "test"}


def create_match(client: TestClient, token: str) -> str:
    response = client.post("/api/matches", json=BOARD, headers=headers(token))
    assert response.status_code == 201, response.text
    match_id: str = response.json()["match_id"]
    return match_id


def test_protected_endpoints_require_token(client: TestClient) -> None:
    assert client.get("/api/matches").status_code == 401
    assert client.post("/api/matches", json=BOARD).status_code == 401


def test_register_rejects_duplicate(client: TestClient) -> None:
    first = client.post("/api/register", json={"username": "alice", "password": "secret123"})
    assert first.status_code == 201
    second = client.post("/api/register", json={"username": "alice", "password": "secret123"})
    assert second.status_code == 400


def test_full_match_flow(client: TestClient) -> None:
    alice = auth_token(client, "alice")
    bob = auth_token(client, "bob")
    match_id = create_match(client, alice)

    joined = client.post(f"/api/matches/{match_id}/join", headers=headers(bob))
    assert joined.status_code == 200
    assert joined.json()["player_count"] == 2

    started = client.post(f"/api/matches/{match_id}/start", headers=headers(alice))
    assert started.status_code == 200
    assert started.json()["status"] == "running"

    board = client.get(f"/api/matches/{match_id}/board", headers=headers(alice))
    assert board.status_code == 200
    assert board.json()["status"] == "active"

    # Reveal one safe cell and confirm the authoritative board updates.
    order = safe_reveal_order(Difficulty(**BOARD), FIXED_SEED, Position(3, 3))
    target = order[0]
    action = client.post(
        f"/api/matches/{match_id}/actions",
        json={"action": "reveal", "row": target.row, "column": target.column},
        headers=headers(alice),
    )
    assert action.status_code == 200
    body = action.json()
    assert body["accepted"] is True
    assert body["snapshot"]["player_count"] == 2


def test_non_owner_cannot_start(client: TestClient) -> None:
    alice = auth_token(client, "alice")
    bob = auth_token(client, "bob")
    match_id = create_match(client, alice)
    client.post(f"/api/matches/{match_id}/join", headers=headers(bob))
    response = client.post(f"/api/matches/{match_id}/start", headers=headers(bob))
    assert response.status_code == 403


def test_client_cannot_forge_score(client: TestClient) -> None:
    alice = auth_token(client, "alice")
    match_id = create_match(client, alice)
    client.post(f"/api/matches/{match_id}/start", headers=headers(alice))

    order = safe_reveal_order(Difficulty(**BOARD), FIXED_SEED, Position(3, 3))
    target = order[0]
    # Inject forbidden fields; the server must ignore them entirely.
    response = client.post(
        f"/api/matches/{match_id}/actions",
        json={
            "action": "reveal",
            "row": target.row,
            "column": target.column,
            "score": 9999,
            "progress": 1.0,
            "ranking": [{"rank": 1, "username": "alice"}],
        },
        headers=headers(alice),
    )
    assert response.status_code == 200
    ranking = response.json()["snapshot"]["ranking"]
    assert ranking[0]["progress"] < 1.0


def test_websocket_receives_broadcast_on_action(client: TestClient) -> None:
    alice = auth_token(client, "alice")
    match_id = create_match(client, alice)
    client.post(f"/api/matches/{match_id}/start", headers=headers(alice))

    with client.websocket_connect(f"/ws/matches/{match_id}?token={alice}") as websocket:
        initial = websocket.receive_json()
        assert initial["match_id"] == match_id

        order = safe_reveal_order(Difficulty(**BOARD), FIXED_SEED, Position(3, 3))
        target = order[0]
        client.post(
            f"/api/matches/{match_id}/actions",
            json={"action": "reveal", "row": target.row, "column": target.column},
            headers=headers(alice),
        )
        broadcast = websocket.receive_json()
        assert broadcast["match_id"] == match_id
        assert broadcast["status"] in {"running", "finished"}


def test_websocket_rejects_bad_token(client: TestClient) -> None:
    alice = auth_token(client, "alice")
    match_id = create_match(client, alice)
    try:
        with client.websocket_connect(f"/ws/matches/{match_id}?token=invalid") as websocket:
            websocket.receive_json()
        raised = False
    except Exception:  # starlette raises on a policy-violation close
        raised = True
    assert raised
