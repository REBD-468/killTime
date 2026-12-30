"""Headless HTTP client for the competitive arena server.

This class owns no Qt state, so it can be exercised directly in tests against a
real server or an in-process ASGI transport. The PySide6 UI calls it from worker
threads and uses a separate ``QWebSocket`` for the live scoreboard feed.
"""

from __future__ import annotations

import threading
from typing import Any
from urllib.parse import quote, urlsplit, urlunsplit

import httpx

from minesweeper.core.difficulty import Difficulty
from minesweeper.core.models import (
    CellState,
    GameStatus,
    Position,
    PublicCell,
    PublicGameState,
)

_CELL_STATES = {state.name.lower(): state for state in CellState}
_GAME_STATES = {state.name.lower(): state for state in GameStatus}


class ArenaClientError(Exception):
    """Raised when a server request fails."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class ArenaClient:
    """A thread-safe synchronous client for the arena REST API."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8765",
        *,
        client: httpx.Client | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._client = client or httpx.Client(
            base_url=self._base_url,
            timeout=10.0,
            trust_env=False,  # A system proxy cannot reach the local network.
        )
        self._token: str | None = None
        self._username: str | None = None
        self._lock = threading.Lock()

    @property
    def base_url(self) -> str:
        """Return the configured server base URL."""
        return self._base_url

    @property
    def token(self) -> str | None:
        """Return the current bearer token, if logged in."""
        return self._token

    @property
    def username(self) -> str | None:
        """Return the logged-in username, if any."""
        return self._username

    def close(self) -> None:
        """Close the underlying HTTP client."""
        self._client.close()

    # -- auth ----------------------------------------------------------------

    def enter(self, nickname: str) -> str:
        """Enter without an account and return the name the server gave."""
        data = self._request("POST", "/api/enter", json={"nickname": nickname})
        self._token = str(data["token"])
        self._username = str(data["username"])
        return self._username

    def register(self, username: str, password: str) -> None:
        """Register a new account."""
        self._request("POST", "/api/register", json={"username": username, "password": password})

    def login(self, username: str, password: str) -> str:
        """Log in and store the issued token for later calls."""
        data = self._request(
            "POST", "/api/login", json={"username": username, "password": password}
        )
        token = str(data["token"])
        self._token = token
        self._username = str(data["username"])
        return token

    # -- matches -------------------------------------------------------------

    def create_match(
        self, rows: int, columns: int, mines: int, *, name: str = "custom"
    ) -> dict[str, Any]:
        """Create a match and return its snapshot."""
        return _as_dict(
            self._request(
                "POST",
                "/api/matches",
                json={"rows": rows, "columns": columns, "mines": mines, "name": name},
                auth=True,
            )
        )

    def list_matches(self) -> list[dict[str, Any]]:
        """List all matches."""
        result = self._request("GET", "/api/matches", auth=True)
        assert isinstance(result, list)
        return [_as_dict(item) for item in result]

    def get_match(self, match_id: str) -> dict[str, Any]:
        """Return a match snapshot."""
        return _as_dict(self._request("GET", f"/api/matches/{match_id}", auth=True))

    def join(self, match_id: str) -> dict[str, Any]:
        """Join a match and return the snapshot."""
        return _as_dict(self._request("POST", f"/api/matches/{match_id}/join", auth=True))

    def leave(self, match_id: str) -> None:
        """Leave a match."""
        self.remove_player(match_id, self._username or "")

    def remove_player(self, match_id: str, username: str) -> None:
        """Remove a player from a match (owner only, except for oneself)."""
        path = f"/api/matches/{match_id}/players/{quote(username, safe='')}"
        self._request("DELETE", path, auth=True)

    def add_agent(self, match_id: str, level: str, actions_per_second: float) -> dict[str, Any]:
        """Seat an agent in the lobby (owner only)."""
        return _as_dict(
            self._request(
                "POST",
                f"/api/matches/{match_id}/agents",
                json={"level": level, "actions_per_second": actions_per_second},
                auth=True,
            )
        )

    def start(self, match_id: str) -> dict[str, Any]:
        """Start a match (owner only)."""
        return _as_dict(self._request("POST", f"/api/matches/{match_id}/start", auth=True))

    def reset(self, match_id: str) -> dict[str, Any]:
        """Reset a match (owner only)."""
        return _as_dict(self._request("POST", f"/api/matches/{match_id}/reset", auth=True))

    def get_board(self, match_id: str) -> dict[str, Any]:
        """Return the caller's own board view."""
        return _as_dict(self._request("GET", f"/api/matches/{match_id}/board", auth=True))

    def submit_action(self, match_id: str, action: str, row: int, column: int) -> dict[str, Any]:
        """Submit a gameplay action and return the action response."""
        return _as_dict(
            self._request(
                "POST",
                f"/api/matches/{match_id}/actions",
                json={"action": action, "row": row, "column": column},
                auth=True,
            )
        )

    # -- websocket url -------------------------------------------------------

    def websocket_url(self, match_id: str) -> str:
        """Build the live-feed WebSocket URL for a match using the token."""
        if self._token is None:
            raise ArenaClientError("尚未登录, 无法建立实时连接")
        parts = urlsplit(self._base_url)
        scheme = "wss" if parts.scheme == "https" else "ws"
        path = f"/ws/matches/{match_id}"
        query = f"token={self._token}"
        return urlunsplit((scheme, parts.netloc, path, query, ""))

    # -- internals -----------------------------------------------------------

    def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        auth: bool = False,
    ) -> Any:
        headers: dict[str, str] = {}
        if auth:
            if self._token is None:
                raise ArenaClientError("尚未登录")
            headers["Authorization"] = f"Bearer {self._token}"
        with self._lock:
            try:
                response = self._client.request(method, path, json=json, headers=headers)
            except httpx.HTTPError as error:
                raise ArenaClientError(f"网络请求失败 {error}") from error
        if response.status_code >= 400:
            raise ArenaClientError(_detail(response), status_code=response.status_code)
        if not response.content:
            return None
        return response.json()


def _as_dict(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ArenaClientError("服务器返回了意外的响应格式")
    return value


def _detail(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return f"HTTP {response.status_code}"
    if isinstance(payload, dict) and "detail" in payload:
        return str(payload["detail"])
    return f"HTTP {response.status_code}"


def board_to_public_state(board: dict[str, Any]) -> PublicGameState:
    """Rebuild a core :class:`PublicGameState` from a server board view."""
    rows = int(board["rows"])
    columns = int(board["columns"])
    grid: list[list[PublicCell]] = [
        [_placeholder(r, c) for c in range(columns)] for r in range(rows)
    ]
    for raw in board["cells"]:
        position = Position(int(raw["row"]), int(raw["column"]))
        grid[position.row][position.column] = PublicCell(
            position=position,
            state=_CELL_STATES[raw["state"]],
            adjacent_mines=raw["adjacent_mines"],
            terminal_has_mine=raw["terminal_has_mine"],
        )
    return PublicGameState(
        rows=rows,
        columns=columns,
        mine_count=int(board["mine_count"]),
        remaining_mines=int(board["remaining_mines"]),
        flag_count=int(board["flag_count"]),
        revealed_safe_count=int(board["revealed_safe_count"]),
        status=_GAME_STATES[board["status"]],
        initialized=bool(board["initialized"]),
        cells=tuple(tuple(row) for row in grid),
    )


def _placeholder(row: int, column: int) -> PublicCell:
    return PublicCell(
        position=Position(row, column),
        state=CellState.HIDDEN,
        adjacent_mines=None,
        terminal_has_mine=None,
    )


def difficulty_label(rows: int, columns: int, mines: int) -> str:
    """Return a short human label for a board shape (used by the UI)."""
    difficulty = Difficulty(rows=rows, columns=columns, mines=mines)
    return f"{difficulty.rows}x{difficulty.columns} / {difficulty.mines}雷"
