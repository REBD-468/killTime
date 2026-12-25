"""FastAPI application exposing the authoritative multiplayer API.

Endpoints are intentionally thin: they authenticate the caller, delegate to the
:class:`~minesweeper.server.matches.MatchManager`, and broadcast the refreshed
authoritative scoreboard to every WebSocket connected to the match.
"""

from collections import defaultdict
from importlib.resources import files
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect, status
from fastapi.responses import HTMLResponse

from minesweeper.server.accounts import AccountError, AccountStore
from minesweeper.server.matches import MatchError, MatchManager
from minesweeper.server.schemas import (
    ActionRequest,
    ActionResponse,
    BoardView,
    CreateMatchRequest,
    LoginRequest,
    MatchSnapshot,
    MatchSummary,
    RegisterRequest,
    TokenResponse,
    difficulty_from_request,
)


class ConnectionManager:
    """Track WebSocket connections per match and broadcast snapshots."""

    def __init__(self) -> None:
        self._rooms: dict[str, set[WebSocket]] = defaultdict(set)

    async def connect(self, match_id: str, websocket: WebSocket) -> None:
        """Accept and register a connection for a match room."""
        await websocket.accept()
        self._rooms[match_id].add(websocket)

    def disconnect(self, match_id: str, websocket: WebSocket) -> None:
        """Remove a connection from a match room."""
        room = self._rooms.get(match_id)
        if room is not None:
            room.discard(websocket)
            if not room:
                self._rooms.pop(match_id, None)

    async def broadcast(self, match_id: str, snapshot: MatchSnapshot) -> None:
        """Send a snapshot to every live connection, dropping dead ones."""
        room = self._rooms.get(match_id)
        if not room:
            return
        payload = snapshot.model_dump()
        dead: list[WebSocket] = []
        for websocket in list(room):
            try:
                await websocket.send_json(payload)
            except Exception:  # a broken socket must not abort the whole broadcast
                dead.append(websocket)
        for websocket in dead:
            self.disconnect(match_id, websocket)


def create_app(
    *,
    account_store: AccountStore | None = None,
    match_manager: MatchManager | None = None,
) -> FastAPI:
    """Build a FastAPI app wired to an account store and match manager."""
    accounts = account_store or AccountStore()
    manager = match_manager or MatchManager()
    connections = ConnectionManager()
    app = FastAPI(title="Classic Minesweeper Arena", version="0.1.0")
    console_html = files("minesweeper.server.web").joinpath("console.html").read_text("utf-8")

    @app.get("/", response_class=HTMLResponse)
    def console() -> str:
        return console_html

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
        return MatchSnapshot.from_match(match, manager)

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

    @app.post("/api/matches", status_code=status.HTTP_201_CREATED)
    def create_match(request: CreateMatchRequest, user: CurrentUser) -> MatchSnapshot:
        try:
            difficulty = difficulty_from_request(request)
        except ValueError as error:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, str(error)) from error
        try:
            match = manager.create_match(user, difficulty, seed=request.seed)
        except MatchError as error:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, error.message) from error
        return MatchSnapshot.from_match(match, manager)

    @app.get("/api/matches")
    def list_matches(user: CurrentUser) -> list[MatchSummary]:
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
            manager.start(match_id, user)
        except MatchError as error:
            raise HTTPException(_match_error_status(error), error.message) from error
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

        await connections.connect(match_id, websocket)
        try:
            await websocket.send_json(snapshot_for(match_id).model_dump())
            while True:
                await websocket.receive_text()
        except WebSocketDisconnect:
            pass
        finally:
            connections.disconnect(match_id, websocket)

    return app


def _match_error_status(error: MatchError) -> int:
    if error.code == "match_not_found":
        return status.HTTP_404_NOT_FOUND
    if error.code in {"not_owner", "not_in_match"}:
        return status.HTTP_403_FORBIDDEN
    return status.HTTP_400_BAD_REQUEST
