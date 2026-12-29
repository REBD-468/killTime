"""Deterministic agent that plays only moves it can prove."""

from collections.abc import Iterator
from dataclasses import dataclass, field

from minesweeper.ai.interface import AgentDecision, CancellationToken, GameInfo
from minesweeper.core import Action, ActionType, CellState, Position, PublicCell, PublicGameState


@dataclass(frozen=True, slots=True)
class Deduction:
    """Cells proven safe or mined, each with the rule that proved it."""

    safe: dict[Position, str] = field(default_factory=dict)
    mines: dict[Position, str] = field(default_factory=dict)


def deduce(state: PublicGameState, token: CancellationToken | None = None) -> Deduction:
    """Apply the two single-number rules until they yield nothing new.

    Proven mines count as known even before they are flagged, so conclusions chain within one
    call. Existing flags are trusted; a number they contradict is skipped.
    """
    result = Deduction()
    numbers = [
        (cell, cell.adjacent_mines, tuple(neighbors_of(state, cell.position)))
        for row in state.cells
        for cell in row
        if cell.adjacent_mines
    ]
    progressed = True
    while progressed:
        progressed = False
        for cell, number, neighbors in numbers:
            if token is not None and token.cancelled:
                return result
            known_mines = 0
            unknown: list[Position] = []
            for neighbor in neighbors:
                position = neighbor.position
                if neighbor.state is CellState.FLAGGED or position in result.mines:
                    known_mines += 1
                elif neighbor.state is CellState.HIDDEN and position not in result.safe:
                    unknown.append(position)

            missing = number - known_mines
            if not unknown or not 0 <= missing <= len(unknown):
                continue
            where = f"{cell.position.row + 1} 行 {cell.position.column + 1} 列的 {number}"
            if missing == 0:
                result.safe.update(dict.fromkeys(unknown, f"安全规则:{where} 已找齐雷"))
                progressed = True
            elif missing == len(unknown):
                reason = f"地雷规则:{where} 只剩这 {missing} 格可放雷"
                result.mines.update(dict.fromkeys(unknown, reason))
                progressed = True
    return result


def certain_decision(known: Deduction) -> AgentDecision | None:
    """Reveal a proven safe cell first, otherwise flag a proven mine."""
    for action_type, candidates in (
        (ActionType.REVEAL, known.safe),
        (ActionType.FLAG, known.mines),
    ):
        if candidates:
            position = min(candidates)
            return AgentDecision(Action(action_type, position), candidates[position])
    return None


def opening_decision(state: PublicGameState) -> AgentDecision:
    """The rule engine places mines after the first reveal, so it is always safe."""
    hidden = [
        cell.position for row in state.cells for cell in row if cell.state is CellState.HIDDEN
    ]
    if not hidden:
        return AgentDecision(None, "没有可翻开的格子")
    center_row, center_column = state.rows // 2, state.columns // 2
    position = min(
        hidden,
        key=lambda cell: (abs(cell.row - center_row) + abs(cell.column - center_column), cell),
    )
    return AgentDecision(Action(ActionType.REVEAL, position), "开局:首次翻开必定安全")


class LogicAgent:
    """Play only proven moves and stop when nothing can be proven."""

    @property
    def name(self) -> str:
        return "逻辑 AI"

    def start_game(self, info: GameInfo) -> None:
        """Every decision is derived from the visible board alone."""

    def choose_action(self, state: PublicGameState, token: CancellationToken) -> AgentDecision:
        if not state.initialized:
            return opening_decision(state)
        return certain_decision(deduce(state, token)) or AgentDecision(
            None, "没有可确定的格子", needs_guess=True
        )


def neighbors_of(state: PublicGameState, position: Position) -> Iterator[PublicCell]:
    """Yield the up to eight cells around a position."""
    for row in range(max(0, position.row - 1), min(state.rows, position.row + 2)):
        for column in range(max(0, position.column - 1), min(state.columns, position.column + 2)):
            if (row, column) != (position.row, position.column):
                yield state.cells[row][column]
