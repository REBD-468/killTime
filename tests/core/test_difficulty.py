import pytest

from minesweeper.core import BEGINNER, EXPERT, INTERMEDIATE, Difficulty


def test_classic_difficulties_have_expected_values() -> None:
    assert (BEGINNER.rows, BEGINNER.columns, BEGINNER.mines) == (9, 9, 10)
    assert (INTERMEDIATE.rows, INTERMEDIATE.columns, INTERMEDIATE.mines) == (16, 16, 40)
    assert (EXPERT.rows, EXPERT.columns, EXPERT.mines) == (16, 30, 99)


@pytest.mark.parametrize(
    ("rows", "columns", "mines", "message"),
    [
        (0, 3, 1, "rows"),
        (-1, 3, 1, "rows"),
        (3, 0, 1, "columns"),
        (3, -1, 1, "columns"),
        (3, 3, -1, "mines"),
        (3, 3, 9, "safe"),
        (1, 1, 1, "safe"),
    ],
)
def test_invalid_difficulty_is_rejected(
    rows: int,
    columns: int,
    mines: int,
    message: str,
) -> None:
    with pytest.raises(ValueError, match=message):
        Difficulty(rows=rows, columns=columns, mines=mines)


def test_zero_mine_board_is_valid() -> None:
    difficulty = Difficulty(rows=2, columns=2, mines=0)
    assert difficulty.mines == 0
