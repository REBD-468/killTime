"""Data shared by the battle rules, interface, and log."""

from dataclasses import dataclass
from enum import Enum, auto
from typing import Final

from minesweeper.core import Action, Difficulty, GameStatus, Position

# Increase when a rule change would alter the outcome of a recorded battle.
RULES_VERSION: Final = 1


class Side(Enum):
    PLAYER = "player"
    AGENT = "agent"

    @property
    def opponent(self) -> "Side":
        return Side.AGENT if self is Side.PLAYER else Side.PLAYER


class BattlePhase(Enum):
    READY = auto()
    RUNNING = auto()
    PAUSED = auto()
    FINISHED = auto()


class BattleReason(Enum):
    """Why a battle ended."""

    COMPLETED = "completed"
    EXPLODED = "exploded"
    SURRENDERED = "surrendered"
    TIED = "tied"
    AGENT_FAILED = "agent_failed"


@dataclass(frozen=True, slots=True)
class BattleConfig:
    """Everything needed to recreate the starting conditions; fixed for the whole battle."""

    difficulty: Difficulty
    seed: int
    agent_name: str
    agent_actions_per_second: float
    agent_think_seconds: float

    @property
    def start(self) -> Position:
        """Both sides open here, which also makes both boards identical."""
        return Position(self.difficulty.rows // 2, self.difficulty.columns // 2)


@dataclass(frozen=True, slots=True)
class BattleResult:
    """``winner`` is ``None`` for a tie and for a battle voided by an agent failure."""

    winner: Side | None
    reason: BattleReason

    @property
    def counts(self) -> bool:
        return self.reason is not BattleReason.AGENT_FAILED


@dataclass(frozen=True, slots=True)
class RecordedAction:
    """An accepted action, timed in seconds since the start without pauses.

    ``guess`` tells whether an agent took a risk; it is ``None`` for the player.
    """

    side: Side
    action: Action
    elapsed: float
    status_after: GameStatus
    guess: bool | None = None
