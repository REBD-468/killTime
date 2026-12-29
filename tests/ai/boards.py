"""Text boards shared by agent tests."""

from minesweeper.core import CellState, GameStatus, Position, PublicCell, PublicGameState


def board(*rows: str, mines: int = 10) -> PublicGameState:
    """Build a snapshot: ``.`` hidden, ``F`` flagged, digits revealed."""

    def cell(row: int, column: int, symbol: str) -> PublicCell:
        position = Position(row, column)
        if symbol == ".":
            return PublicCell(position, CellState.HIDDEN, None)
        if symbol == "F":
            return PublicCell(position, CellState.FLAGGED, None)
        return PublicCell(position, CellState.REVEALED, int(symbol))

    cells = tuple(
        tuple(cell(r, c, symbol) for c, symbol in enumerate(line)) for r, line in enumerate(rows)
    )
    flags = "".join(rows).count("F")
    revealed = sum(symbol.isdigit() for symbol in "".join(rows))
    return PublicGameState(
        len(rows),
        len(rows[0]),
        mines,
        mines - flags,
        flags,
        revealed,
        GameStatus.ACTIVE,
        True,
        cells,
    )
