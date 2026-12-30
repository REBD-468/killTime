"""Server-authoritative match sessions.

A :class:`Match` runs a same-seed speed race: every player owns an independent
:class:`~minesweeper.core.game.MinesweeperGame` created from the *same*
difficulty and seed, and the server reveals the *same* fixed safe start cell for
everyone when the match starts. Identical seed plus identical first reveal yields
an identical mine layout, so all boards are provably fair and reproducible.

Clients never report scores. They submit actions; the server applies them through
the core engine and computes progress, finish time and ranking itself.
"""

from __future__ import annotations

import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum, auto

from minesweeper.ai import AGENT_LEVELS
from minesweeper.core.difficulty import Difficulty
from minesweeper.core.game import MinesweeperGame
from minesweeper.core.models import (
    Action,
    ActionResult,
    ActionType,
    GameStatus,
    Position,
    PublicGameState,
)

_ACTION_TYPES: dict[str, ActionType] = {
    "reveal": ActionType.REVEAL,
    "flag": ActionType.FLAG,
    "unflag": ActionType.UNFLAG,
    "chord": ActionType.CHORD,
}
_MAX_SEED = 2**31 - 1
MAX_PLAYERS = 8
MAX_MATCHES = 100
MIN_AGENT_SPEED = 0.5
MAX_AGENT_SPEED = 5.0


class MatchStatus(Enum):
    """Lifecycle of a match."""

    LOBBY = auto()
    RUNNING = auto()
    FINISHED = auto()


class MatchError(Exception):
    """Raised when a match operation is rejected."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True, slots=True)
class AgentSeat:
    """Settings of a player that the server plays."""

    level: str
    actions_per_second: float


@dataclass(slots=True)
class PlayerSession:
    """One player's authoritative game inside a match."""

    username: str
    join_order: int
    game: MinesweeperGame
    finished_at: float | None = None
    outcome: GameStatus | None = None
    agent: AgentSeat | None = None

    @property
    def safe_total(self) -> int:
        """Total number of safe (non-mine) cells on the board."""
        difficulty = self.game.difficulty
        return difficulty.rows * difficulty.columns - difficulty.mines

    @property
    def progress(self) -> float:
        """Fraction of safe cells revealed, in ``[0.0, 1.0]``."""
        total = self.safe_total
        if total <= 0:
            return 1.0
        return self.game.revealed_safe_count / total


@dataclass(slots=True)
class Match:
    """Authoritative state for a single competitive match."""

    match_id: str
    owner: str
    difficulty: Difficulty
    seed: int
    start_position: Position
    status: MatchStatus = MatchStatus.LOBBY
    players: dict[str, PlayerSession] = field(default_factory=dict)
    created_at: float = 0.0
    started_at: float | None = None
    finished_at: float | None = None
    # Counts starts and resets, so that work begun for an earlier round can be recognized.
    round: int = 0


@dataclass(frozen=True, slots=True)
class RankEntry:
    """A player's computed standing within a match."""

    rank: int
    username: str
    status: GameStatus
    progress: float
    elapsed: float | None
    is_agent: bool = False


class MatchManager:
    """Create and drive matches with authoritative, reproducible state."""

    def __init__(
        self,
        *,
        clock: Callable[[], float] | None = None,
        seed_factory: Callable[[], int] | None = None,
    ) -> None:
        self._clock = clock or time.monotonic
        self._seed_factory = seed_factory or (lambda: secrets.randbelow(_MAX_SEED))
        self._matches: dict[str, Match] = {}
        self._lock = threading.RLock()

    # -- creation and lookup -------------------------------------------------

    def create_match(
        self,
        owner: str,
        difficulty: Difficulty,
        *,
        seed: int | None = None,
        start_position: Position | None = None,
    ) -> Match:
        """Create a new match in the lobby and auto-join the owner."""
        resolved_seed = self._seed_factory() if seed is None else int(seed)
        start = start_position or Position(difficulty.rows // 2, difficulty.columns // 2)
        if not self._in_bounds(difficulty, start):
            raise MatchError("invalid_start", "起始格超出棋盘范围")
        with self._lock:
            if len(self._matches) >= MAX_MATCHES:
                raise MatchError("too_many_matches", "房间数量已达上限")
            match_id = self._new_match_id()
            match = Match(
                match_id=match_id,
                owner=owner,
                difficulty=difficulty,
                seed=resolved_seed,
                start_position=start,
                created_at=self._clock(),
            )
            self._matches[match_id] = match
            self._add_player(match, owner)
            return match

    def list_matches(self) -> list[Match]:
        """Return all matches in creation order."""
        with self._lock:
            return list(self._matches.values())

    def get_match(self, match_id: str) -> Match:
        """Return a match or raise :class:`MatchError`."""
        with self._lock:
            match = self._matches.get(match_id)
            if match is None:
                raise MatchError("match_not_found", "比赛不存在")
            return match

    # -- lobby operations ----------------------------------------------------

    def join(self, match_id: str, username: str) -> PlayerSession:
        """Join a lobby match, or return to a match at any time."""
        with self._lock:
            match = self.get_match(match_id)
            if username in match.players:
                return match.players[username]
            self._require_lobby(match)
            return self._add_player(match, username)

    def add_agent(self, match_id: str, by_username: str, seat: AgentSeat) -> PlayerSession:
        """Let the owner seat an agent before the match starts."""
        if seat.level not in AGENT_LEVELS:
            raise MatchError("invalid_agent", f"未知 AI 难度 {seat.level}")
        if not MIN_AGENT_SPEED <= seat.actions_per_second <= MAX_AGENT_SPEED:
            raise MatchError("invalid_agent", "AI 速度超出范围")
        with self._lock:
            match = self.get_match(match_id)
            if by_username != match.owner:
                raise MatchError("not_owner", "只有房主可以添加 AI")
            self._require_lobby(match)
            # The space keeps agent names apart from any name a person can choose.
            base = name = f"{seat.level} AI"
            number = 2
            while name in match.players:
                name, number = f"{base} {number}", number + 1
            session = self._add_player(match, name)
            session.agent = seat
            return session

    def remove_player(self, match_id: str, by_username: str, username: str) -> Match | None:
        """Leave a match, or remove someone as its owner; return ``None`` if it closed.

        The next person takes over from an owner who leaves. Without people the match closes.
        """
        with self._lock:
            match = self.get_match(match_id)
            if by_username not in {username, match.owner}:
                raise MatchError("not_owner", "只有房主可以移除其他玩家")
            if match.players.pop(username, None) is None:
                raise MatchError("not_in_match", "该玩家不在比赛中")
            people = [s for s in self._ordered_players(match) if s.agent is None]
            if not people:
                del self._matches[match_id]
                return None
            if username == match.owner:
                match.owner = people[0].username
            self._maybe_finish(match)
            return match

    def close(self, match_id: str) -> None:
        """Discard a match, if it still exists."""
        with self._lock:
            self._matches.pop(match_id, None)

    def agent_turn(self, match_id: str, round_number: int, username: str) -> PublicGameState | None:
        """Return the board an agent should act on, or ``None`` once its game is over."""
        with self._lock:
            match = self._matches.get(match_id)
            if (
                match is None
                or match.round != round_number
                or match.status is not MatchStatus.RUNNING
            ):
                return None
            session = match.players.get(username)
            if session is None or session.finished_at is not None:
                return None
            return session.game.public_state()

    def start(self, match_id: str, by_username: str) -> Match:
        """Start the match: reveal the shared safe cell for every player."""
        with self._lock:
            match = self.get_match(match_id)
            if by_username != match.owner:
                raise MatchError("not_owner", "只有房主可以开始比赛")
            if match.status is not MatchStatus.LOBBY:
                raise MatchError("match_already_started", "比赛已开始或已结束")
            if not match.players:
                raise MatchError("no_players", "没有玩家无法开始")

            match.status = MatchStatus.RUNNING
            match.round += 1
            match.started_at = self._clock()
            for session in self._ordered_players(match):
                self._reveal_start(match, session)
            self._maybe_finish(match)
            return match

    def reset(self, match_id: str, by_username: str) -> Match:
        """Return a match to the lobby with fresh boards for all players."""
        with self._lock:
            match = self.get_match(match_id)
            if by_username != match.owner:
                raise MatchError("not_owner", "只有房主可以重置比赛")
            match.seed = self._seed_factory()
            match.round += 1
            match.status = MatchStatus.LOBBY
            match.started_at = None
            match.finished_at = None
            for session in match.players.values():
                session.game = MinesweeperGame(match.difficulty, seed=match.seed)
                session.finished_at = None
                session.outcome = None
            return match

    # -- gameplay ------------------------------------------------------------

    def apply(
        self, match_id: str, username: str, action_type: str, row: int, column: int
    ) -> ActionResult:
        """Apply a player action through the authoritative engine."""
        with self._lock:
            match = self.get_match(match_id)
            if match.status is not MatchStatus.RUNNING:
                raise MatchError("match_not_running", "比赛未在进行中")
            session = match.players.get(username)
            if session is None:
                raise MatchError("not_in_match", "你不在该比赛中")

            resolved = _ACTION_TYPES.get(action_type.lower())
            if resolved is None:
                raise MatchError("invalid_action", f"未知动作类型 {action_type}")

            action = Action(action_type=resolved, position=Position(row, column))
            result = session.game.apply_action(action)
            if result.accepted:
                self._record_finish(match, session)
                self._maybe_finish(match)
            return result

    def player_board(self, match_id: str, username: str) -> PublicGameState:
        """Return a player's own public board snapshot."""
        with self._lock:
            match = self.get_match(match_id)
            session = match.players.get(username)
            if session is None:
                raise MatchError("not_in_match", "你不在该比赛中")
            return session.game.public_state()

    def ranking(self, match_id: str) -> list[RankEntry]:
        """Return the authoritative standings for a match."""
        with self._lock:
            match = self.get_match(match_id)
            return self._compute_ranking(match)

    # -- internals -----------------------------------------------------------

    def _compute_ranking(self, match: Match) -> list[RankEntry]:
        def sort_key(session: PlayerSession) -> tuple[int, float, float, int]:
            status = session.outcome or session.game.status
            if status is GameStatus.WON:
                group = 0
                # Earlier finish ranks first.
                finish = session.finished_at if session.finished_at is not None else 0.0
                return (group, finish, 0.0, session.join_order)
            if status is GameStatus.LOST:
                group = 2
                # Among losers, more progress ranks first.
                return (group, -session.progress, 0.0, session.join_order)
            group = 1
            return (group, -session.progress, 0.0, session.join_order)

        ordered = sorted(match.players.values(), key=sort_key)
        entries: list[RankEntry] = []
        for index, session in enumerate(ordered, start=1):
            status = session.outcome or session.game.status
            entries.append(
                RankEntry(
                    rank=index,
                    username=session.username,
                    status=status,
                    progress=session.progress,
                    elapsed=self._elapsed(match, session),
                    is_agent=session.agent is not None,
                )
            )
        return entries

    def _elapsed(self, match: Match, session: PlayerSession) -> float | None:
        if match.started_at is None:
            return None
        end = session.finished_at if session.finished_at is not None else self._clock()
        return max(0.0, end - match.started_at)

    def _add_player(self, match: Match, username: str) -> PlayerSession:
        if len(match.players) >= MAX_PLAYERS:
            raise MatchError("match_full", f"房间最多 {MAX_PLAYERS} 名玩家")
        session = PlayerSession(
            username=username,
            join_order=1 + max((s.join_order for s in match.players.values()), default=-1),
            game=MinesweeperGame(match.difficulty, seed=match.seed),
        )
        match.players[username] = session
        return session

    @staticmethod
    def _require_lobby(match: Match) -> None:
        if match.status is not MatchStatus.LOBBY:
            raise MatchError("match_already_started", "比赛已开始后不能加入")

    def _reveal_start(self, match: Match, session: PlayerSession) -> None:
        action = Action(action_type=ActionType.REVEAL, position=match.start_position)
        session.game.apply_action(action)
        self._record_finish(match, session)

    def _record_finish(self, match: Match, session: PlayerSession) -> None:
        if session.finished_at is not None:
            return
        status = session.game.status
        if status in {GameStatus.WON, GameStatus.LOST}:
            session.finished_at = self._clock()
            session.outcome = status

    def _maybe_finish(self, match: Match) -> None:
        if match.status is not MatchStatus.RUNNING:
            return
        if all(session.finished_at is not None for session in match.players.values()):
            match.status = MatchStatus.FINISHED
            match.finished_at = self._clock()

    def _ordered_players(self, match: Match) -> list[PlayerSession]:
        return sorted(match.players.values(), key=lambda session: session.join_order)

    def _new_match_id(self) -> str:
        while True:
            candidate = secrets.token_hex(4)
            if candidate not in self._matches:
                return candidate

    @staticmethod
    def _in_bounds(difficulty: Difficulty, position: Position) -> bool:
        return 0 <= position.row < difficulty.rows and 0 <= position.column < difficulty.columns
