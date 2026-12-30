"""Guests, agents, leaving, returning, and invitations."""

from __future__ import annotations

import asyncio

import pytest
from fastapi.testclient import TestClient

from minesweeper.ai import AGENT_LEVELS
from minesweeper.core.models import Position
from minesweeper.server import app as app_module
from minesweeper.server.accounts import AccountError, AccountStore
from minesweeper.server.agents import AgentRunner
from minesweeper.server.app import create_app
from minesweeper.server.matches import (
    MAX_PLAYERS,
    AgentSeat,
    MatchError,
    MatchManager,
    MatchStatus,
)

from .conftest import headers

BOARD = {"rows": 9, "columns": 9, "mines": 10, "name": "beginner"}


def enter(client: TestClient, nickname: str) -> tuple[str, dict[str, str]]:
    response = client.post("/api/enter", json={"nickname": nickname})
    assert response.status_code == 200, response.text
    return response.json()["username"], headers(response.json()["token"])


def create(client: TestClient, owner: dict[str, str]) -> str:
    match_id: str = client.post("/api/matches", json=BOARD, headers=owner).json()["match_id"]
    return match_id


def test_guests_enter_with_a_nickname_and_every_session_is_its_own_player(
    client: TestClient,
) -> None:
    first, first_headers = enter(client, " 小明 ")
    second, second_headers = enter(client, "小明")
    assert (first, second) == ("小明", "小明2")
    assert client.get("/api/me", headers=second_headers).json() == {"username": "小明2"}
    client.post("/api/logout", headers=first_headers)
    assert client.get("/api/me", headers=first_headers).status_code == 401
    assert enter(client, "小明")[0] == "小明"


def test_nicknames_are_limited_and_cannot_take_an_account_name() -> None:
    accounts = AccountStore()
    accounts.register("alice", "secret123")
    assert accounts.enter("alice")[1] == "alice2"
    for bad in ("", "   ", "a" * 13, "<b>x</b>", "a b", "x\n"[:1] + "\u202e"):
        with pytest.raises(AccountError):
            accounts.enter(bad)


def test_seed_is_secret_until_the_match_has_finished(
    client: TestClient, manager: MatchManager
) -> None:
    _, owner = enter(client, "a")
    match_id = create(client, owner)
    url = f"/api/matches/{match_id}"
    assert client.get(url, headers=owner).json()["seed"] is None
    assert client.post(f"{url}/start", headers=owner).json()["seed"] is None
    mine = min(manager.get_match(match_id).players["a"].game._mine_positions)
    reply = client.post(
        f"{url}/actions",
        json={"action": "reveal", "row": mine.row, "column": mine.column},
        headers=owner,
    ).json()
    assert reply["snapshot"]["status"] == "finished"
    assert reply["snapshot"]["seed"] is not None


def test_player_returns_to_a_running_match_but_strangers_cannot_join(client: TestClient) -> None:
    _, owner = enter(client, "a")
    match_id = create(client, owner)
    client.post(f"/api/matches/{match_id}/start", headers=owner)
    assert client.post(f"/api/matches/{match_id}/join", headers=owner).status_code == 200
    _, stranger = enter(client, "b")
    assert client.post(f"/api/matches/{match_id}/join", headers=stranger).status_code == 400


def test_leaving_passes_ownership_and_the_last_person_closes_the_room(client: TestClient) -> None:
    _, a = enter(client, "a")
    _, b = enter(client, "b")
    match_id = create(client, a)
    players = f"/api/matches/{match_id}/players"
    client.post(f"/api/matches/{match_id}/join", headers=b)
    client.post(f"/api/matches/{match_id}/agents", json={"level": "简单"}, headers=a)

    assert client.delete(f"{players}/a", headers=b).status_code == 403
    assert client.delete(f"{players}/a", headers=a).status_code == 200
    snapshot = client.get(f"/api/matches/{match_id}", headers=b).json()
    assert snapshot["owner"] == "b"
    assert client.delete(f"{players}/b", headers=b).status_code == 200  # Only an agent is left.
    assert client.get(f"/api/matches/{match_id}", headers=b).status_code == 404


def test_someone_leaving_can_decide_a_running_match(manager: MatchManager) -> None:
    difficulty = app_module.difficulty_from_request(app_module.CreateMatchRequest(**BOARD))
    match = manager.create_match("a", difficulty)
    manager.join(match.match_id, "b")
    manager.start(match.match_id, "a")
    mine = min(match.players["a"].game._mine_positions)
    manager.apply(match.match_id, "a", "reveal", mine.row, mine.column)
    assert match.status is MatchStatus.RUNNING
    manager.remove_player(match.match_id, "b", "b")
    assert match.status is MatchStatus.FINISHED


def test_only_the_owner_seats_valid_agents_before_the_start(client: TestClient) -> None:
    _, a = enter(client, "a")
    _, b = enter(client, "b")
    match_id = create(client, a)
    url = f"/api/matches/{match_id}/agents"
    client.post(f"/api/matches/{match_id}/join", headers=b)
    assert client.post(url, json={"level": "普通"}, headers=b).status_code == 403
    assert client.post(url, json={"level": "神级"}, headers=a).status_code == 400
    too_fast = {"level": "普通", "actions_per_second": 50}
    assert client.post(url, json=too_fast, headers=a).status_code == 400
    for _ in range(2):
        reply = client.post(url, json={"level": "普通"}, headers=a)
    names = [entry["username"] for entry in reply.json()["ranking"]]
    assert names == ["a", "b", "普通 AI", "普通 AI 2"]
    assert [entry["is_agent"] for entry in reply.json()["ranking"]] == [False, False, True, True]
    for _ in range(MAX_PLAYERS - 4):
        assert client.post(url, json={"level": "专家"}, headers=a).status_code == 200
    assert client.post(url, json={"level": "专家"}, headers=a).status_code == 400
    client.post(f"/api/matches/{match_id}/start", headers=a)
    assert client.post(url, json={"level": "普通"}, headers=a).status_code == 400


def run_agents(manager: MatchManager, match, *, meanwhile=None) -> list[str]:
    """Play the agent seats with almost no delay; return the matches reported as changed."""
    changes: list[str] = []

    async def main() -> None:
        async def changed(match_id: str) -> None:
            changes.append(match_id)
            if meanwhile is not None:
                meanwhile()

        runner = AgentRunner(manager, changed)
        runner.start(match)
        await asyncio.wait_for(asyncio.gather(*runner._tasks), 30)
        await runner.stop()

    asyncio.run(main())
    return changes


def agent_match(manager: MatchManager, level: str):
    difficulty = app_module.difficulty_from_request(app_module.CreateMatchRequest(**BOARD))
    match = manager.create_match("a", difficulty)
    session = manager.add_agent(match.match_id, "a", AgentSeat(level, 5.0))
    session.agent = AgentSeat(level, 1000.0)
    manager.start(match.match_id, "a")
    return match, session


@pytest.mark.parametrize("level", list(AGENT_LEVELS))
def test_agents_play_to_the_end_without_touching_other_boards(
    manager: MatchManager, level: str
) -> None:
    match, session = agent_match(manager, level)
    untouched = manager.player_board(match.match_id, "a")
    changes = run_agents(manager, match)
    assert session.finished_at is not None
    assert changes and set(changes) == {match.match_id}
    assert manager.player_board(match.match_id, "a") == untouched


def test_agents_stop_when_the_match_is_reset(manager: MatchManager) -> None:
    match, session = agent_match(manager, "专家")
    changes = run_agents(manager, match, meanwhile=lambda: manager.reset(match.match_id, "a"))
    assert len(changes) == 1
    assert match.status is MatchStatus.LOBBY
    assert session.game.revealed_safe_count == 0


def test_a_failing_agent_leaves_so_that_the_match_can_finish(
    manager: MatchManager, monkeypatch
) -> None:
    match, _ = agent_match(manager, "普通")

    def broken(seconds: float):
        raise RuntimeError("boom")

    monkeypatch.setattr("minesweeper.server.agents.AGENT_LEVELS", {"普通": broken})
    run_agents(manager, match)
    assert list(match.players) == ["a"]


def test_connection_state_is_shared(client: TestClient) -> None:
    name, owner = enter(client, "a")
    match_id = create(client, owner)
    token = owner["Authorization"].split()[1]

    def connected() -> bool:
        ranking = client.get(f"/api/matches/{match_id}", headers=owner).json()["ranking"]
        return bool(ranking[0]["connected"])

    assert not connected()
    with client.websocket_connect(f"/ws/matches/{match_id}?token={token}") as socket:
        assert socket.receive_json()["ranking"][0] | {"elapsed": None} == {
            "rank": 1,
            "username": name,
            "status": "ready",
            "progress": 0.0,
            "elapsed": None,
            "is_agent": False,
            "connected": True,
        }
        assert connected()


def test_abandoned_rooms_are_closed(client: TestClient, monkeypatch) -> None:
    _, owner = enter(client, "a")
    match_id = create(client, owner)
    assert len(client.get("/api/matches", headers=owner).json()) == 1
    later = app_module.monotonic() + app_module.ABANDONED_SECONDS + 1
    monkeypatch.setattr(app_module, "monotonic", lambda: later)
    assert client.get("/api/matches", headers=owner).json() == []
    assert client.get(f"/api/matches/{match_id}", headers=owner).status_code == 404


def test_room_count_is_limited(manager: MatchManager, monkeypatch) -> None:
    monkeypatch.setattr("minesweeper.server.matches.MAX_MATCHES", 1)
    difficulty = app_module.difficulty_from_request(app_module.CreateMatchRequest(**BOARD))
    manager.create_match("a", difficulty)
    with pytest.raises(MatchError):
        manager.create_match("a", difficulty)


def test_invitations_only_encode_this_server(client: TestClient) -> None:
    assert client.get("/api/info").json() == {"urls": []}
    assert client.get("/qr.svg").status_code == 404
    with TestClient(create_app(public_urls=["http://192.168.1.4:8765"])) as public:
        assert public.get("/api/info").json() == {"urls": ["http://192.168.1.4:8765"]}
        _, owner = enter(public, "a")
        image = public.get(f"/qr.svg?room={create(public, owner)}")
        assert image.headers["content-type"] == "image/svg+xml"
        assert b"<svg" in image.content
        assert public.get("/qr.svg?room=http://example.com").status_code == 404


def test_shared_start_is_the_same_for_everyone(client: TestClient, manager: MatchManager) -> None:
    _, a = enter(client, "a")
    match_id = create(client, a)
    client.post(f"/api/matches/{match_id}/agents", json={"level": "专家"}, headers=a)
    client.post(f"/api/matches/{match_id}/start", headers=a)
    match = manager.get_match(match_id)
    boards = [session.game._mine_positions for session in match.players.values()]
    assert boards[0] == boards[1]
    assert match.start_position == Position(4, 4)
