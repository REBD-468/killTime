"""Rebuild a recorded game step by step and check it against the record."""

from minesweeper.battle import RULES_VERSION, RecordedAction, Side
from minesweeper.core import Action, ActionType, MinesweeperGame, PublicGameState
from minesweeper.history.record import GameRecord, state_digest


class ReplayError(Exception):
    """The record cannot be replayed, or does not lead to the recorded result."""


class Replay:
    """A cursor over the recorded actions. Position ``n`` is the board after ``n`` actions."""

    def __init__(self, record: GameRecord) -> None:
        if record.rules_version > RULES_VERSION:
            raise ReplayError("record was made with newer game rules")
        self._record = record
        self._games: dict[Side, MinesweeperGame] = {}
        self._position = 0
        self._restart()

    @property
    def record(self) -> GameRecord:
        return self._record

    @property
    def sides(self) -> tuple[Side, ...]:
        return tuple(self._games)

    @property
    def position(self) -> int:
        return self._position

    @property
    def length(self) -> int:
        return len(self._record.actions)

    @property
    def last_action(self) -> RecordedAction | None:
        """The action that led to the current position."""
        return self._record.actions[self._position - 1] if self._position else None

    def step(self) -> bool:
        """Apply the next action; return ``False`` at the end."""
        if self._position >= self.length:
            return False
        entry = self._record.actions[self._position]
        game = self._games.get(entry.side)
        if game is None:
            raise ReplayError(f"action {self._position + 1} belongs to an unknown side")
        result = game.apply_action(entry.action)
        if not result.accepted or result.status_after is not entry.status_after:
            raise ReplayError(f"action {self._position + 1} does not match the record")
        self._position += 1
        return True

    def seek(self, position: int) -> None:
        position = max(0, min(position, self.length))
        if position < self._position:
            self._restart()
        while self._position < position:
            self.step()

    def state(self, side: Side) -> PublicGameState:
        return self._games[side].public_state()

    def progress(self, side: Side) -> float:
        difficulty = self._record.difficulty
        safe_cells = difficulty.rows * difficulty.columns - difficulty.mines
        return self._games[side].revealed_safe_count / safe_cells

    def elapsed(self, side: Side) -> float:
        """This side's clock at the current position."""
        final = self._record.sides[side].elapsed
        if self._position == self.length:
            return final
        entry = self.last_action
        return 0.0 if entry is None else min(entry.elapsed, final)

    def action_count(self, side: Side) -> int:
        return sum(entry.side is side for entry in self._record.actions[: self._position])

    def _restart(self) -> None:
        self._position = 0
        self._games = {
            side: MinesweeperGame(self._record.difficulty, seed=self._record.seed)
            for side in Side
            if side in self._record.sides
        }
        if self._record.opening is not None:
            for game in self._games.values():
                if not game.apply_action(Action(ActionType.REVEAL, self._record.opening)).accepted:
                    raise ReplayError("the opening does not fit the board")


def verify_record(record: GameRecord) -> None:
    """Replay everything and compare the final boards; raise ``ReplayError`` on a mismatch."""
    replay = Replay(record)
    replay.seek(replay.length)
    for side, summary in record.sides.items():
        state = replay.state(side)
        # Records from schema version 1 have no digest, but every action was still compared.
        if (
            state.status is not summary.status
            or abs(replay.progress(side) - summary.progress) > 1e-5
            or replay.action_count(side) != summary.actions
            or summary.digest not in {None, state_digest(state)}
        ):
            raise ReplayError("the final board does not match the record")
