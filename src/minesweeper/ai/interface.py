"""Contracts between the game and any agent.

Agents receive only :class:`GameInfo` and immutable public snapshots. Neither carries the
board seed nor hidden mine positions, so an agent cannot reconstruct the answer board.
"""

from dataclasses import dataclass
from threading import Event
from time import monotonic
from typing import Final, Protocol

from minesweeper.core import Action, PublicCell, PublicGameState

# Increase when an agent plays differently, so that statistics can tell versions apart.
AI_VERSION: Final = 1

# The core already exposes an answer-free cell; agents share it instead of a parallel type.
VisibleCell = PublicCell


@dataclass(frozen=True, slots=True)
class GameInfo:
    """Rules of the current board that every player is allowed to know."""

    rows: int
    columns: int
    mine_count: int


@dataclass(frozen=True, slots=True)
class AgentDecision:
    """The next action and why it was chosen.

    No action ends the run. ``needs_guess`` then marks a normal outcome, where nothing more can
    be proven, rather than a failure. ``guess`` marks an action that might hit a mine as far as
    the agent can tell.
    """

    action: Action | None
    reason: str = ""
    needs_guess: bool = False
    guess: bool = False


class CancellationToken:
    """Thread-safe cooperative cancellation with an optional deadline."""

    def __init__(self, timeout_seconds: float | None = None) -> None:
        self._event = Event()
        self._deadline = None if timeout_seconds is None else monotonic() + timeout_seconds

    def cancel(self) -> None:
        self._event.set()

    @property
    def expired(self) -> bool:
        """Whether the decision deadline has passed."""
        return self._deadline is not None and monotonic() >= self._deadline

    @property
    def cancelled(self) -> bool:
        """Whether the agent should stop computing, for either reason."""
        return self._event.is_set() or self.expired


class MinesweeperAgent(Protocol):
    """A player that chooses actions from public information only."""

    @property
    def name(self) -> str: ...

    def start_game(self, info: GameInfo) -> None:
        """Forget previous games. Called on the UI thread, so it must return quickly."""
        ...

    def choose_action(self, state: PublicGameState, token: CancellationToken) -> AgentDecision:
        """Choose one action. May run on a worker thread; long loops must poll ``token``."""
        ...
