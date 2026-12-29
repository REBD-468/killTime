"""Authoritative rules and clock of one battle."""

from collections.abc import Callable
from datetime import UTC, datetime
from time import perf_counter

from minesweeper.battle.models import (
    RULES_VERSION,
    BattleConfig,
    BattlePhase,
    BattleReason,
    BattleResult,
    RecordedAction,
    Side,
)
from minesweeper.core import (
    Action,
    ActionResult,
    ActionType,
    GameStatus,
    MinesweeperGame,
    PublicGameState,
)


class BattleMatch:
    """Race two independent games that share size, mines, seed, and opening.

    A mine loses at once. Otherwise the first side to finish wins, unless the opponent finishes
    within ``TIE_WINDOW`` seconds, so the result is settled only after that window.
    """

    TIE_WINDOW = 0.05

    def __init__(self, config: BattleConfig, *, clock: Callable[[], float] = perf_counter) -> None:
        self._config = config
        self._clock = clock
        self._games = {side: MinesweeperGame(config.difficulty, seed=config.seed) for side in Side}
        self._phase = BattlePhase.READY
        self._result: BattleResult | None = None
        self._resumed_at = 0.0
        self._banked = 0.0
        self._finish_times: dict[Side, float] = {}
        self._actions: list[RecordedAction] = []
        self._started_at: datetime | None = None

    @property
    def config(self) -> BattleConfig:
        return self._config

    @property
    def phase(self) -> BattlePhase:
        return self._phase

    @property
    def result(self) -> BattleResult | None:
        return self._result

    @property
    def actions(self) -> tuple[RecordedAction, ...]:
        return tuple(self._actions)

    def begin(self) -> None:
        """Open the shared safe start for both sides and start the clock."""
        if self._phase is not BattlePhase.READY:
            raise RuntimeError("battle already started")
        opening = Action(ActionType.REVEAL, self._config.start)
        for side, game in self._games.items():
            if game.apply_action(opening).status_after is GameStatus.WON:
                self._finish_times[side] = 0.0
        self._started_at = datetime.now(UTC)
        self._resumed_at = self._clock()
        self._phase = BattlePhase.RUNNING
        self.update()

    def pause(self) -> None:
        self.update()
        if self._phase is BattlePhase.RUNNING:
            self._banked = self._now()
            self._phase = BattlePhase.PAUSED

    def resume(self) -> None:
        if self._phase is BattlePhase.PAUSED:
            self._resumed_at = self._clock()
            self._phase = BattlePhase.RUNNING

    def apply(self, side: Side, action: Action) -> ActionResult:
        """Apply an action to one side's own board, if the battle is still open."""
        self.update()
        game = self._games[side]
        if self._phase is not BattlePhase.RUNNING:
            return ActionResult(
                False, action, (), game.status, game.status, reason="battle_not_running"
            )
        elapsed = self._now()
        result = game.apply_action(action)
        if not result.accepted:
            return result
        self._actions.append(RecordedAction(side, action, elapsed, result.status_after))
        if result.status_after is GameStatus.LOST:
            self._finish_times[side] = elapsed
            self._finish(BattleResult(side.opponent, BattleReason.EXPLODED), elapsed)
        elif result.status_after is GameStatus.WON:
            self._finish_times[side] = elapsed
            self.update()
        return result

    def surrender(self, side: Side) -> None:
        self.update()
        if self._phase in {BattlePhase.RUNNING, BattlePhase.PAUSED}:
            self._finish(BattleResult(side.opponent, BattleReason.SURRENDERED), self._now())

    def void(self) -> None:
        """End without a winner because the agent could not continue."""
        self.update()
        if self._phase in {BattlePhase.RUNNING, BattlePhase.PAUSED}:
            self._finish(BattleResult(None, BattleReason.AGENT_FAILED), self._now())

    def update(self) -> None:
        """Settle a completed race once the tie window has passed. Call this regularly."""
        if self._phase is not BattlePhase.RUNNING or not self._finish_times:
            return
        if len(self._finish_times) == len(Side):
            self._finish(BattleResult(None, BattleReason.TIED), max(self._finish_times.values()))
            return
        ((side, finished),) = self._finish_times.items()
        if self._now() > finished + self.TIE_WINDOW:
            self._finish(BattleResult(side, BattleReason.COMPLETED), finished)

    def public_state(self, side: Side) -> PublicGameState:
        return self._games[side].public_state()

    def elapsed(self, side: Side) -> float:
        """Seconds this side has played; stops when it finishes or the battle ends."""
        return self._finish_times.get(side, self._now())

    def progress(self, side: Side) -> float:
        """Share of safe cells revealed, from 0 to 1."""
        difficulty = self._config.difficulty
        safe = difficulty.rows * difficulty.columns - difficulty.mines
        return self._games[side].revealed_safe_count / safe

    def action_count(self, side: Side) -> int:
        return sum(entry.side is side for entry in self._actions)

    def to_record(self) -> dict[str, object]:
        """Describe a finished battle completely enough to replay it."""
        if self._result is None or self._started_at is None:
            raise RuntimeError("battle has not finished")
        config, result = self._config, self._result
        return {
            "mode": "battle",
            "rules_version": RULES_VERSION,
            "started_at": self._started_at.isoformat(),
            "board": {
                "name": config.difficulty.name,
                "rows": config.difficulty.rows,
                "columns": config.difficulty.columns,
                "mines": config.difficulty.mines,
                "seed": config.seed,
                "start": [config.start.row, config.start.column],
            },
            "agent": {
                "name": config.agent_name,
                "actions_per_second": config.agent_actions_per_second,
                "think_seconds": config.agent_think_seconds,
            },
            "actions": [
                {
                    "side": entry.side.value,
                    "type": entry.action.action_type.name.lower(),
                    "row": entry.action.position.row,
                    "column": entry.action.position.column,
                    "elapsed": round(entry.elapsed, 6),
                    "status": entry.status_after.name.lower(),
                }
                for entry in self._actions
            ],
            "result": {
                "winner": None if result.winner is None else result.winner.value,
                "reason": result.reason.value,
                "sides": {
                    side.value: {
                        "elapsed": round(self.elapsed(side), 6),
                        "progress": round(self.progress(side), 6),
                        "actions": self.action_count(side),
                        "status": self._games[side].status.name.lower(),
                    }
                    for side in Side
                },
            },
        }

    def _now(self) -> float:
        if self._phase is not BattlePhase.RUNNING:
            return self._banked
        return self._banked + self._clock() - self._resumed_at

    def _finish(self, result: BattleResult, elapsed: float) -> None:
        self._banked = elapsed
        self._phase = BattlePhase.FINISHED
        self._result = result
