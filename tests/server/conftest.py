"""Shared fixtures and helpers for server tests."""

from __future__ import annotations

from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient

from minesweeper.core.difficulty import Difficulty
from minesweeper.core.game import MinesweeperGame
from minesweeper.core.models import Action, ActionType, Position
from minesweeper.server.accounts import AccountStore
from minesweeper.server.app import create_app
from minesweeper.server.matches import MatchManager

FIXED_SEED = 123_456


def make_counter_clock() -> Callable[[], float]:
    """Return a monotonic clock that advances by one on each call."""
    state = {"value": 0.0}

    def clock() -> float:
        state["value"] += 1.0
        return state["value"]

    return clock


@pytest.fixture
def manager() -> MatchManager:
    """A deterministic match manager with a fixed seed and counter clock."""
    return MatchManager(clock=make_counter_clock(), seed_factory=lambda: FIXED_SEED)


@pytest.fixture
def accounts() -> AccountStore:
    """A fresh in-memory account store."""
    return AccountStore()


@pytest.fixture
def client(manager: MatchManager, accounts: AccountStore) -> Iterator[TestClient]:
    """A TestClient wired to the deterministic manager and account store."""
    app = create_app(account_store=accounts, match_manager=manager)
    with TestClient(app) as test_client:
        yield test_client


def auth_token(client: TestClient, username: str, password: str = "secret123") -> str:
    """Register and log in a user, returning a bearer token."""
    client.post("/api/register", json={"username": username, "password": password})
    response = client.post("/api/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    token: str = response.json()["token"]
    return token


def headers(token: str) -> dict[str, str]:
    """Build an Authorization header dict for a token."""
    return {"Authorization": f"Bearer {token}"}


def find_mines(difficulty: Difficulty, seed: int, start: Position) -> set[Position]:
    """Discover mine positions for a deterministic board via fresh probes."""
    mines: set[Position] = set()
    for row in range(difficulty.rows):
        for column in range(difficulty.columns):
            probe = MinesweeperGame(difficulty, seed=seed)
            probe.apply_action(Action(ActionType.REVEAL, start))
            result = probe.apply_action(Action(ActionType.REVEAL, Position(row, column)))
            if result.exploded == Position(row, column):
                mines.add(Position(row, column))
    return mines


def safe_reveal_order(difficulty: Difficulty, seed: int, start: Position) -> list[Position]:
    """Return every safe cell except the start, a winning reveal order."""
    mines = find_mines(difficulty, seed, start)
    return [
        Position(row, column)
        for row in range(difficulty.rows)
        for column in range(difficulty.columns)
        if Position(row, column) not in mines and Position(row, column) != start
    ]
