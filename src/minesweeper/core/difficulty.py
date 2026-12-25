"""Board difficulty definitions."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Difficulty:
    """Validated board dimensions and mine count."""

    rows: int
    columns: int
    mines: int
    name: str = "custom"

    def __post_init__(self) -> None:
        if self.rows <= 0:
            raise ValueError("rows must be greater than zero")
        if self.columns <= 0:
            raise ValueError("columns must be greater than zero")
        if self.mines < 0:
            raise ValueError("mines cannot be negative")
        if self.mines >= self.rows * self.columns:
            raise ValueError("at least one cell must be safe")


BEGINNER = Difficulty(rows=9, columns=9, mines=10, name="beginner")
INTERMEDIATE = Difficulty(rows=16, columns=16, mines=40, name="intermediate")
EXPERT = Difficulty(rows=16, columns=30, mines=99, name="expert")
