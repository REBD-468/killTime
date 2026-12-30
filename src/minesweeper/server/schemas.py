"""Pydantic request/response models for the multiplayer HTTP + WebSocket API."""

from __future__ import annotations

from collections.abc import Container

from pydantic import BaseModel, Field

from minesweeper.core.difficulty import Difficulty
from minesweeper.core.models import ActionResult, PublicGameState
from minesweeper.server.matches import Match, MatchManager, MatchStatus, RankEntry


class RegisterRequest(BaseModel):
    """Account registration payload."""

    username: str
    password: str


class LoginRequest(BaseModel):
    """Login payload."""

    username: str
    password: str


class EnterRequest(BaseModel):
    """Guest entry payload."""

    nickname: str


class AddAgentRequest(BaseModel):
    """Seat an agent in a lobby."""

    level: str
    actions_per_second: float = 1.0


class ServerInfo(BaseModel):
    """Addresses at which other devices can reach this server."""

    urls: list[str]


class TokenResponse(BaseModel):
    """Issued bearer token for an authenticated session."""

    token: str
    username: str


class CreateMatchRequest(BaseModel):
    """Create-match payload. Clients choose board shape but never the outcome."""

    rows: int = Field(ge=1, le=40)
    columns: int = Field(ge=1, le=60)
    mines: int = Field(ge=1)
    name: str = "custom"
    seed: int | None = None


class ActionRequest(BaseModel):
    """A single gameplay action submitted by a client."""

    action: str
    row: int = Field(ge=0)
    column: int = Field(ge=0)


class CellView(BaseModel):
    """Serialized public cell (never leaks a hidden mine)."""

    row: int
    column: int
    state: str
    adjacent_mines: int | None
    terminal_has_mine: bool | None


class BoardView(BaseModel):
    """Serialized public board snapshot for the requesting player."""

    rows: int
    columns: int
    mine_count: int
    remaining_mines: int
    flag_count: int
    revealed_safe_count: int
    status: str
    initialized: bool
    cells: list[CellView]

    @classmethod
    def from_state(cls, state: PublicGameState) -> BoardView:
        """Build a board view from a core public game state."""
        cells = [
            CellView(
                row=cell.position.row,
                column=cell.position.column,
                state=cell.state.name.lower(),
                adjacent_mines=cell.adjacent_mines,
                terminal_has_mine=cell.terminal_has_mine,
            )
            for row in state.cells
            for cell in row
        ]
        return cls(
            rows=state.rows,
            columns=state.columns,
            mine_count=state.mine_count,
            remaining_mines=state.remaining_mines,
            flag_count=state.flag_count,
            revealed_safe_count=state.revealed_safe_count,
            status=state.status.name.lower(),
            initialized=state.initialized,
            cells=cells,
        )


class RankView(BaseModel):
    """One player's standing in a match."""

    rank: int
    username: str
    status: str
    progress: float
    elapsed: float | None
    is_agent: bool
    connected: bool

    @classmethod
    def from_entry(cls, entry: RankEntry, connected: Container[str]) -> RankView:
        """Build a rank view from a computed standing."""
        return cls(
            rank=entry.rank,
            username=entry.username,
            status=entry.status.name.lower(),
            progress=round(entry.progress, 4),
            elapsed=None if entry.elapsed is None else round(entry.elapsed, 3),
            is_agent=entry.is_agent,
            connected=entry.is_agent or entry.username in connected,
        )


class MatchSnapshot(BaseModel):
    """Authoritative scoreboard broadcast to every player in a match.

    The seed would give away every mine, so it stays ``None`` until the match has finished.
    """

    match_id: str
    owner: str
    status: str
    rows: int
    columns: int
    mines: int
    seed: int | None
    round: int
    player_count: int
    ranking: list[RankView]

    @classmethod
    def from_match(
        cls, match: Match, manager: MatchManager, connected: Container[str] = ()
    ) -> MatchSnapshot:
        """Build a snapshot, computing authoritative ranking from the manager."""
        return cls(
            match_id=match.match_id,
            owner=match.owner,
            status=match.status.name.lower(),
            rows=match.difficulty.rows,
            columns=match.difficulty.columns,
            mines=match.difficulty.mines,
            seed=match.seed if match.status is MatchStatus.FINISHED else None,
            round=match.round,
            player_count=len(match.players),
            ranking=[
                RankView.from_entry(entry, connected) for entry in manager.ranking(match.match_id)
            ],
        )


class MatchSummary(BaseModel):
    """Compact match listing entry."""

    match_id: str
    owner: str
    status: str
    rows: int
    columns: int
    mines: int
    player_count: int

    @classmethod
    def from_match(cls, match: Match) -> MatchSummary:
        """Build a summary from a match."""
        return cls(
            match_id=match.match_id,
            owner=match.owner,
            status=match.status.name.lower(),
            rows=match.difficulty.rows,
            columns=match.difficulty.columns,
            mines=match.difficulty.mines,
            player_count=len(match.players),
        )


class ActionResponse(BaseModel):
    """Result of an action plus the player's refreshed board and scoreboard."""

    accepted: bool
    reason: str | None
    status_after: str
    board: BoardView
    snapshot: MatchSnapshot

    @classmethod
    def build(
        cls,
        result: ActionResult,
        board: PublicGameState,
        snapshot: MatchSnapshot,
    ) -> ActionResponse:
        """Assemble the action response from engine output and snapshots."""
        return cls(
            accepted=result.accepted,
            reason=result.reason,
            status_after=result.status_after.name.lower(),
            board=BoardView.from_state(board),
            snapshot=snapshot,
        )


def difficulty_from_request(request: CreateMatchRequest) -> Difficulty:
    """Translate a create-match request into a validated core difficulty."""
    return Difficulty(
        rows=request.rows,
        columns=request.columns,
        mines=request.mines,
        name=request.name,
    )
