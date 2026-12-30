"""FastAPI application exposing the authoritative multiplayer API.

Endpoints are intentionally thin: they authenticate the caller, delegate to the
:class:`~minesweeper.server.matches.MatchManager`, and broadcast the refreshed
authoritative scoreboard to every WebSocket connected to the match.
"""

from collections import defaultdict
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from importlib.resources import files
from io import BytesIO
from time import monotonic
from typing import Annotated

import segno
from fastapi import Depends, FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect, status
from fastapi.responses import HTMLResponse, Response

from minesweeper.server.accounts import AccountError, AccountStore
from minesweeper.server.agents import AgentRunner
from minesweeper.server.matches import AgentSeat, MatchError, MatchManager
from minesweeper.server.schemas import (
    ActionRequest,
    ActionResponse,
    AddAgentRequest,
    BoardView,
    CreateMatchRequest,
    EnterRequest,
    LoginRequest,
    MatchSnapshot,
    MatchSummary,
    RegisterRequest,
    ServerInfo,
    TokenResponse,
    difficulty_from_request,
)

ABANDONED_SECONDS = 600


class ConnectionManager:
    """Track WebSocket connections per match and broadcast snapshots."""

    def __init__(self) -> None:
        self._rooms: dict[str, dict[WebSocket, str]] = defaultdict(dict)
        self._last_used: dict[str, float] = {}

    async def connect(self, match_id: str, websocket: WebSocket, username: str) -> None:
        """Accept and register a connection for a match room."""
        await websocket.accept()
        self._rooms[match_id][websocket] = username
        self.touch(match_id)

    def disconnect(self, match_id: str, websocket: WebSocket) -> None:
        """Remove a connection from a match room."""
        room = self._rooms.get(match_id)
        if room is not None and room.pop(websocket, None) is not None:
            self.touch(match_id)
            if not room:
                self._rooms.pop(match_id, None)

    def usernames(self, match_id: str) -> set[str]:
        """Return who is connected to a match."""
        return set(self._rooms.get(match_id, {}).values())

    def touch(self, match_id: str) -> None:
        """Note that a match is in use."""
        self._last_used[match_id] = monotonic()

    def abandoned(self, match_id: str) -> bool:
        """Whether nobody has been connected to a match for a long time."""
        idle = monotonic() - self._last_used.setdefault(match_id, monotonic())
        return match_id not in self._rooms and idle > ABANDONED_SECONDS

    def forget(self, match_id: str) -> None:
        self._last_used.pop(match_id, None)

    async def broadcast(
        self, match_id: str, snapshot: MatchSnapshot, *, exclude: WebSocket | None = None
    ) -> None:
        """Send a snapshot to every live connection, dropping dead ones."""
        room = self._rooms.get(match_id)
        if not room:
            return
        payload = snapshot.model_dump()
        for websocket in list(room):
            if websocket is exclude:
                continue
            try:
                await websocket.send_json(payload)
            except Exception:  # a broken socket must not abort the whole broadcast
                self.disconnect(match_id, websocket)


def create_app(
    *,
    account_store: AccountStore | None = None,
    match_manager: MatchManager | None = None,
    public_urls: Sequence[str] = (),
) -> FastAPI:
    """Build a FastAPI app wired to an account store and match manager.

    ``public_urls`` are the addresses to hand to players on other devices, best first.
    """
    accounts = account_store or AccountStore()
    manager = match_manager or MatchManager()
    connections = ConnectionManager()

    async def broadcast_current(match_id: str) -> None:
        try:
            snapshot = snapshot_for(match_id)
        except MatchError:  # closed in the meantime
            return
        await connections.broadcast(match_id, snapshot)

    agents = AgentRunner(manager, broadcast_current)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await agents.stop()

    app = FastAPI(title="Classic Minesweeper Arena", version="0.1.0", lifespan=lifespan)
    pages = files("minesweeper.server.web")
    play_html = pages.joinpath("play.html").read_text("utf-8")
    console_html = pages.joinpath("console.html").read_text("utf-8")

    @app.get("/", response_class=HTMLResponse)
    def play() -> str:
        return play_html

    @app.get("/console", response_class=HTMLResponse)
    def console() -> str:
        return console_html

    @app.get("/api/info")
    def info() -> ServerInfo:
        return ServerInfo(urls=list(public_urls))

    @app.get("/qr.svg")
    def qr_code(room: str = "") -> Response:
        """Encode the address of this server, and optionally of one of its rooms."""
        if not public_urls:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "服务器未对局域网开放")
        url = public_urls[0]
        if room:
            try:
                url += f"/?room={manager.get_match(room).match_id}"
            except MatchError as error:
                raise HTTPException(status.HTTP_404_NOT_FOUND, error.message) from error
        buffer = BytesIO()
        segno.make(url, micro=False).save(buffer, kind="svg", scale=6, border=3, light="white")
        return Response(buffer.getvalue(), media_type="image/svg+xml")

    def current_user(authorization: Annotated[str | None, Header()] = None) -> str:
        if not authorization or not authorization.lower().startswith("bearer "):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "缺少或非法的授权令牌")
        token = authorization.split(" ", 1)[1].strip()
        username = accounts.resolve_token(token)
        if username is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "令牌无效或已过期")
        return username

    CurrentUser = Annotated[str, Depends(current_user)]

    def snapshot_for(match_id: str) -> MatchSnapshot:
        match = manager.get_match(match_id)
        return MatchSnapshot.from_match(match, manager, connections.usernames(match_id))

    def close_abandoned() -> None:
        for match in manager.list_matches():
            if connections.abandoned(match.match_id):
                manager.close(match.match_id)
                connections.forget(match.match_id)

    @app.post("/api/register", status_code=status.HTTP_201_CREATED)
    def register(request: RegisterRequest) -> dict[str, str]:
        try:
            accounts.register(request.username, request.password)
        except AccountError as error:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, error.message) from error
        return {"username": request.username.strip()}

    @app.post("/api/login")
    def login(request: LoginRequest) -> TokenResponse:
        try:
            token = accounts.login(request.username, request.password)
        except AccountError as error:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, error.message) from error
        return TokenResponse(token=token, username=request.username.strip())

    @app.post("/api/enter")
    def enter(request: EnterRequest) -> TokenResponse:
        try:
            token, username = accounts.enter(request.nickname)
        except AccountError as error:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, error.message) from error
        return TokenResponse(token=token, username=username)

    @app.get("/api/me")
    def me(user: CurrentUser) -> dict[str, str]:
        return {"username": user}

    @app.post("/api/logout")
    def logout(user: CurrentUser, authorization: Annotated[str, Header()]) -> None:
        accounts.logout(authorization.split(" ", 1)[1].strip())

    @app.post("/api/matches", status_code=status.HTTP_201_CREATED)
    def create_match(request: CreateMatchRequest, user: CurrentUser) -> MatchSnapshot:
        try:
            difficulty = difficulty_from_request(request)
        except ValueError as error:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, str(error)) from error
        close_abandoned()
        try:
            match = manager.create_match(user, difficulty, seed=request.seed)
        except MatchError as error:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, error.message) from error
        connections.touch(match.match_id)
        return snapshot_for(match.match_id)

    @app.get("/api/matches")
    def list_matches(user: CurrentUser) -> list[MatchSummary]:
        close_abandoned()
        return [MatchSummary.from_match(match) for match in manager.list_matches()]

    @app.get("/api/matches/{match_id}")
    def get_match(match_id: str, user: CurrentUser) -> MatchSnapshot:
        try:
            return snapshot_for(match_id)
        except MatchError as error:
            raise HTTPException(status.HTTP_404_NOT_FOUND, error.message) from error

    @app.post("/api/matches/{match_id}/join")
    async def join_match(match_id: str, user: CurrentUser) -> MatchSnapshot:
        try:
            manager.join(match_id, user)
        except MatchError as error:
            raise HTTPException(_match_error_status(error), error.message) from error
        snapshot = snapshot_for(match_id)
        await connections.broadcast(match_id, snapshot)
        return snapshot

    @app.post("/api/matches/{match_id}/start")
    async def start_match(match_id: str, user: CurrentUser) -> MatchSnapshot:
        try:
            match = manager.start(match_id, user)
        except MatchError as error:
            raise HTTPException(_match_error_status(error), error.message) from error
        agents.start(match)
        snapshot = snapshot_for(match_id)
        await connections.broadcast(match_id, snapshot)
        return snapshot

    @app.post("/api/matches/{match_id}/reset")
    async def reset_match(match_id: str, user: CurrentUser) -> MatchSnapshot:
        try:
            manager.reset(match_id, user)
        except MatchError as error:
            raise HTTPException(_match_error_status(error), error.message) from error
        snapshot = snapshot_for(match_id)
        await connections.broadcast(match_id, snapshot)
        return snapshot

    @app.post("/api/matches/{match_id}/agents")
    async def add_agent(
        match_id: str, request: AddAgentRequest, user: CurrentUser
    ) -> MatchSnapshot:
        seat = AgentSeat(request.level, request.actions_per_second)
        try:
            manager.add_agent(match_id, user, seat)
        except MatchError as error:
            raise HTTPException(_match_error_status(error), error.message) from error
        snapshot = snapshot_for(match_id)
        await connections.broadcast(match_id, snapshot)
        return snapshot

    @app.delete("/api/matches/{match_id}/players/{username}")
    async def remove_player(match_id: str, username: str, user: CurrentUser) -> None:
        try:
            manager.remove_player(match_id, user, username)
        except MatchError as error:
            raise HTTPException(_match_error_status(error), error.message) from error
        await broadcast_current(match_id)

    @app.get("/api/matches/{match_id}/board")
    def get_board(match_id: str, user: CurrentUser) -> BoardView:
        try:
            return BoardView.from_state(manager.player_board(match_id, user))
        except MatchError as error:
            raise HTTPException(_match_error_status(error), error.message) from error

    @app.post("/api/matches/{match_id}/actions")
    async def submit_action(
        match_id: str, request: ActionRequest, user: CurrentUser
    ) -> ActionResponse:
        try:
            result = manager.apply(match_id, user, request.action, request.row, request.column)
            board = manager.player_board(match_id, user)
        except MatchError as error:
            raise HTTPException(_match_error_status(error), error.message) from error
        snapshot = snapshot_for(match_id)
        await connections.broadcast(match_id, snapshot)
        return ActionResponse.build(result, board, snapshot)

    @app.websocket("/ws/matches/{match_id}")
    async def match_feed(websocket: WebSocket, match_id: str, token: str = "") -> None:
        username = accounts.resolve_token(token)
        if username is None:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        try:
            manager.get_match(match_id)
        except MatchError:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return

        await connections.connect(match_id, websocket, username)
        try:
            snapshot = snapshot_for(match_id)
            await websocket.send_json(snapshot.model_dump())
            await connections.broadcast(match_id, snapshot, exclude=websocket)
            while True:
                await websocket.receive_text()
        except WebSocketDisconnect:
            pass
        finally:
            connections.disconnect(match_id, websocket)
            await broadcast_current(match_id)

    return app


def _match_error_status(error: MatchError) -> int:
    if error.code == "match_not_found":
        return status.HTTP_404_NOT_FOUND
    if error.code in {"not_owner", "not_in_match"}:
        return status.HTTP_403_FORBIDDEN
    return status.HTTP_400_BAD_REQUEST
