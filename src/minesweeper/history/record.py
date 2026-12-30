"""One self-contained, replayable description of a finished game."""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from hashlib import sha256
from typing import Any, Final

from minesweeper import __version__
from minesweeper.ai import AI_VERSION
from minesweeper.battle import RULES_VERSION, BattleMatch, RecordedAction, Side
from minesweeper.core import (
    Action,
    ActionType,
    Difficulty,
    GameStatus,
    Position,
    PublicGameState,
)

# Version 1 is the battle log of M8. Version 2 adds the other modes, the agent version,
# whether each agent action was a guess, and a digest of the final boards.
SCHEMA_VERSION: Final = 2


class RecordError(ValueError):
    """The data is not a game record this version can read."""


class GameMode(Enum):
    SOLO = "solo"
    WATCH = "watch"
    BATTLE = "battle"


@dataclass(frozen=True, slots=True)
class AgentInfo:
    """``None`` marks a value that was not recorded or does not apply."""

    name: str
    version: int | None = AI_VERSION
    actions_per_second: float | None = None
    think_seconds: float | None = None


@dataclass(frozen=True, slots=True)
class SideSummary:
    elapsed: float
    progress: float
    actions: int
    status: GameStatus
    digest: str | None = None


@dataclass(frozen=True, slots=True)
class GameRecord:
    """``opening`` was revealed on every board before the first recorded action."""

    mode: GameMode
    started_at: str
    difficulty: Difficulty
    seed: int
    opening: Position | None
    agent: AgentInfo | None
    actions: tuple[RecordedAction, ...]
    winner: Side | None
    reason: str
    sides: Mapping[Side, SideSummary]
    game_version: str = __version__
    rules_version: int = RULES_VERSION

    def to_json(self) -> dict[str, object]:
        agent = self.agent
        return {
            "schema_version": SCHEMA_VERSION,
            "game_version": self.game_version,
            "rules_version": self.rules_version,
            "mode": self.mode.value,
            "started_at": self.started_at,
            "board": {
                "name": self.difficulty.name,
                "rows": self.difficulty.rows,
                "columns": self.difficulty.columns,
                "mines": self.difficulty.mines,
                "seed": self.seed,
                "start": None if self.opening is None else [self.opening.row, self.opening.column],
            },
            "agent": None
            if agent is None
            else {
                "name": agent.name,
                "version": agent.version,
                "actions_per_second": agent.actions_per_second,
                "think_seconds": agent.think_seconds,
            },
            "actions": [
                {
                    "side": entry.side.value,
                    "type": entry.action.action_type.name.lower(),
                    "row": entry.action.position.row,
                    "column": entry.action.position.column,
                    "elapsed": round(entry.elapsed, 6),
                    "status": entry.status_after.name.lower(),
                    "guess": entry.guess,
                }
                for entry in self.actions
            ],
            "result": {
                "winner": None if self.winner is None else self.winner.value,
                "reason": self.reason,
                "sides": {
                    side.value: {
                        "elapsed": round(summary.elapsed, 6),
                        "progress": round(summary.progress, 6),
                        "actions": summary.actions,
                        "status": summary.status.name.lower(),
                        "digest": summary.digest,
                    }
                    for side, summary in self.sides.items()
                },
            },
        }

    @classmethod
    def from_json(cls, raw: object) -> "GameRecord":
        """Read a record of this or any earlier schema version."""
        try:
            return cls._decode(raw)
        except RecordError:
            raise
        except (KeyError, TypeError, ValueError, AttributeError) as error:
            raise RecordError(f"invalid game record: {error!r}") from error

    @classmethod
    def _decode(cls, raw: Any) -> "GameRecord":
        version = raw["schema_version"]
        if type(version) is not int or not 1 <= version <= SCHEMA_VERSION:
            raise RecordError(f"unsupported schema version: {version!r}")
        board, result, agent = raw["board"], raw["result"], raw["agent"]
        difficulty = Difficulty(
            rows=int(board["rows"]),
            columns=int(board["columns"]),
            mines=int(board["mines"]),
            name=str(board["name"]),
        )
        start = board["start"]
        winner = result["winner"]
        return cls(
            mode=GameMode(raw["mode"]),
            started_at=str(raw["started_at"]),
            difficulty=difficulty,
            seed=int(board["seed"]),
            opening=None if start is None else Position(int(start[0]), int(start[1])),
            agent=None
            if agent is None
            else AgentInfo(
                name=str(agent["name"]),
                version=agent.get("version"),
                actions_per_second=agent["actions_per_second"],
                think_seconds=agent["think_seconds"],
            ),
            actions=tuple(
                RecordedAction(
                    side=Side(entry["side"]),
                    action=Action(
                        ActionType[entry["type"].upper()],
                        Position(int(entry["row"]), int(entry["column"])),
                    ),
                    elapsed=float(entry["elapsed"]),
                    status_after=GameStatus[entry["status"].upper()],
                    guess=entry.get("guess"),
                )
                for entry in raw["actions"]
            ),
            winner=None if winner is None else Side(winner),
            reason=str(result["reason"]),
            sides={
                Side(side): SideSummary(
                    elapsed=float(summary["elapsed"]),
                    progress=float(summary["progress"]),
                    actions=int(summary["actions"]),
                    status=GameStatus[summary["status"].upper()],
                    digest=summary.get("digest"),
                )
                for side, summary in result["sides"].items()
            },
            game_version=str(raw["game_version"]),
            rules_version=int(raw["rules_version"]),
        )


def state_digest(state: PublicGameState) -> str:
    """Fingerprint everything visible on a board."""
    cells = ";".join(
        f"{cell.state.name},{cell.adjacent_mines},{cell.terminal_has_mine}"
        for row in state.cells
        for cell in row
    )
    return sha256(f"{state.status.name}|{cells}".encode()).hexdigest()


def record_battle(match: BattleMatch) -> GameRecord:
    """Describe a finished battle."""
    result, started_at = match.result, match.started_at
    if result is None or started_at is None:
        raise ValueError("battle has not finished")
    config = match.config
    return GameRecord(
        mode=GameMode.BATTLE,
        started_at=started_at.isoformat(),
        difficulty=config.difficulty,
        seed=config.seed,
        opening=config.start,
        agent=AgentInfo(
            name=config.agent_name,
            actions_per_second=config.agent_actions_per_second,
            think_seconds=config.agent_think_seconds,
        ),
        actions=match.actions,
        winner=result.winner,
        reason=result.reason.value,
        sides={
            side: SideSummary(
                elapsed=match.elapsed(side),
                progress=match.progress(side),
                actions=match.action_count(side),
                status=(state := match.public_state(side)).status,
                digest=state_digest(state),
            )
            for side in Side
        },
    )
