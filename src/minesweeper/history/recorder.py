"""Collect the actions of a game played on a single board."""

from collections.abc import Callable
from datetime import UTC, datetime
from time import perf_counter

from minesweeper.battle import RecordedAction, Side
from minesweeper.core import Action, GameStatus, MinesweeperGame
from minesweeper.history.record import (
    AgentInfo,
    GameMode,
    GameRecord,
    SideSummary,
    state_digest,
)


class GameRecorder:
    """Time actions from the first reveal, leaving out pauses."""

    def __init__(self, side: Side, *, clock: Callable[[], float] = perf_counter) -> None:
        self._side = side
        self._clock = clock
        self._started_at: datetime | None = None
        self._banked = 0.0
        self._resumed_at: float | None = None
        self._actions: list[RecordedAction] = []

    @property
    def elapsed(self) -> float:
        if self._resumed_at is None:
            return self._banked
        return self._banked + self._clock() - self._resumed_at

    def add(self, action: Action, status_after: GameStatus, guess: bool | None = None) -> None:
        """Record an accepted action; the first reveal starts the clock."""
        if self._started_at is None and status_after is not GameStatus.READY:
            self._started_at = datetime.now(UTC)
            self._resumed_at = self._clock()
        self._actions.append(RecordedAction(self._side, action, self.elapsed, status_after, guess))

    def pause(self) -> None:
        self._banked = self.elapsed
        self._resumed_at = None

    def resume(self) -> None:
        if self._started_at is not None and self._resumed_at is None:
            self._resumed_at = self._clock()

    def finish(self, game: MinesweeperGame, reason: str, agent: AgentInfo | None) -> GameRecord:
        """Describe the game as it stands. It must have a seed, or it could not be replayed."""
        if game.seed is None or self._started_at is None:
            raise ValueError("only a started game with a known seed can be recorded")
        self.pause()
        state = game.public_state()
        safe_cells = state.rows * state.columns - state.mine_count
        return GameRecord(
            mode=GameMode.SOLO if self._side is Side.PLAYER else GameMode.WATCH,
            started_at=self._started_at.isoformat(),
            difficulty=game.difficulty,
            seed=game.seed,
            opening=None,
            agent=agent,
            actions=tuple(self._actions),
            winner=self._side if state.status is GameStatus.WON else None,
            reason=reason,
            sides={
                self._side: SideSummary(
                    elapsed=self._actions[-1].elapsed,
                    progress=state.revealed_safe_count / safe_cells,
                    actions=len(self._actions),
                    status=state.status,
                    digest=state_digest(state),
                )
            },
        )
