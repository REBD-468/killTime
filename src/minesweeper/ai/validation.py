"""Legality checks for actions returned by an agent."""

from minesweeper.core import (
    Action,
    ActionType,
    CellState,
    GameStatus,
    Position,
    PublicGameState,
)


def validate_action(state: PublicGameState, action: object) -> str | None:
    """Return why an agent action is malformed or illegal, or ``None`` when it is playable.

    Agents are pluggable, so types are checked at runtime. Chord flag counts are left to the
    rule engine, which stays the final authority on every action.
    """
    if not isinstance(action, Action) or not isinstance(action.action_type, ActionType):
        return "malformed_action"
    position = action.position
    if (
        not isinstance(position, Position)
        or type(position.row) is not int
        or type(position.column) is not int
    ):
        return "malformed_action"
    if state.status in {GameStatus.WON, GameStatus.LOST}:
        return "game_finished"
    if not (0 <= position.row < state.rows and 0 <= position.column < state.columns):
        return "position_out_of_bounds"

    cell_state = state.cell_at(position).state
    required = {
        ActionType.REVEAL: CellState.HIDDEN,
        ActionType.FLAG: CellState.HIDDEN,
        ActionType.UNFLAG: CellState.FLAGGED,
        ActionType.CHORD: CellState.REVEALED,
    }[action.action_type]
    if cell_state is not required:
        return f"cell_is_{cell_state.name.lower()}"
    return None
