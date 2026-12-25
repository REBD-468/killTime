from collections.abc import Iterable

import pytest

from minesweeper.core import Difficulty, GameStatus, MinesweeperGame, Position


@pytest.fixture
def configured_game():
    def factory(
        *,
        rows: int,
        columns: int,
        mines: Iterable[Position],
    ) -> MinesweeperGame:
        mine_positions = set(mines)
        game = MinesweeperGame(
            Difficulty(rows=rows, columns=columns, mines=len(mine_positions)),
            seed=0,
        )
        game._mine_positions = mine_positions
        game._initialized = True
        game._status = GameStatus.ACTIVE

        for row in range(rows):
            for column in range(columns):
                position = Position(row, column)
                cell = game._cell(position)
                cell.has_mine = position in mine_positions
                cell.adjacent_mines = 0

        for row in range(rows):
            for column in range(columns):
                position = Position(row, column)
                cell = game._cell(position)
                if not cell.has_mine:
                    cell.adjacent_mines = sum(
                        game._cell(neighbor).has_mine for neighbor in game._neighbors(position)
                    )
        return game

    return factory
