"""Data models shared by the Minesweeper rule engine."""

from dataclasses import dataclass
from enum import Enum, auto


@dataclass(frozen=True, order=True, slots=True)
class Position:
    """A zero-based board coordinate."""

    row: int
    column: int


class CellState(Enum):
    """Player-visible state of a cell."""

    HIDDEN = auto()
    REVEALED = auto()
    FLAGGED = auto()


class GameStatus(Enum):
    """Lifecycle state of a game."""

    READY = auto()
    ACTIVE = auto()
    WON = auto()
    LOST = auto()


class ActionType(Enum):
    """Actions accepted by the rule engine."""

    REVEAL = auto()
    FLAG = auto()
    UNFLAG = auto()
    CHORD = auto()


@dataclass(frozen=True, slots=True)
class Action:
    """A requested change to one board position."""

    action_type: ActionType
    position: Position


@dataclass(slots=True)
class Cell:
    """Internal cell data. This type is never included in a public snapshot."""

    has_mine: bool = False
    adjacent_mines: int = 0
    state: CellState = CellState.HIDDEN


@dataclass(frozen=True, slots=True)
class PublicCell:
    """A cell representation that does not reveal hidden board answers."""

    position: Position
    state: CellState
    adjacent_mines: int | None
    terminal_has_mine: bool | None = None


@dataclass(frozen=True, slots=True)
class PublicGameState:
    """Immutable board snapshot suitable for a UI or a future AI agent."""

    rows: int
    columns: int
    mine_count: int
    remaining_mines: int
    flag_count: int
    revealed_safe_count: int
    status: GameStatus
    initialized: bool
    cells: tuple[tuple[PublicCell, ...], ...]

    def cell_at(self, position: Position) -> PublicCell:
        """Return a cell from the immutable snapshot."""
        if not (0 <= position.row < self.rows and 0 <= position.column < self.columns):
            raise IndexError(f"Position out of bounds: {position}")
        return self.cells[position.row][position.column]


@dataclass(frozen=True, slots=True)
class ActionResult:
    """Outcome of applying an action to a game."""

    accepted: bool
    action: Action
    changed: tuple[Position, ...]
    status_before: GameStatus
    status_after: GameStatus
    reason: str | None = None
    exploded: Position | None = None
