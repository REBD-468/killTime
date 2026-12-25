"""Pure Python Minesweeper rule engine."""

from collections import deque
from collections.abc import Iterator
from random import Random

from minesweeper.core.difficulty import Difficulty
from minesweeper.core.models import (
    Action,
    ActionResult,
    ActionType,
    Cell,
    CellState,
    GameStatus,
    Position,
    PublicCell,
    PublicGameState,
)


class MinesweeperGame:
    """Own a board and apply all game state changes through actions."""

    def __init__(self, difficulty: Difficulty, *, seed: int | None = None) -> None:
        self._difficulty = difficulty
        self._seed = seed
        self._random = Random(seed)
        self._cells = [[Cell() for _ in range(difficulty.columns)] for _ in range(difficulty.rows)]
        self._mine_positions: set[Position] = set()
        self._status = GameStatus.READY
        self._initialized = False
        self._flag_count = 0
        self._revealed_safe_count = 0

    @property
    def difficulty(self) -> Difficulty:
        """Return the immutable difficulty configuration."""
        return self._difficulty

    @property
    def seed(self) -> int | None:
        """Return the seed supplied when the game was created."""
        return self._seed

    @property
    def status(self) -> GameStatus:
        """Return the current lifecycle status."""
        return self._status

    @property
    def initialized(self) -> bool:
        """Whether mines have been placed after the first reveal."""
        return self._initialized

    @property
    def flag_count(self) -> int:
        """Return the number of currently flagged cells."""
        return self._flag_count

    @property
    def remaining_mines(self) -> int:
        """Return the display counter of mines minus placed flags."""
        return self._difficulty.mines - self._flag_count

    @property
    def revealed_safe_count(self) -> int:
        """Return the number of revealed non-mine cells."""
        return self._revealed_safe_count

    def apply_action(self, action: Action) -> ActionResult:
        """Validate and apply one action."""
        status_before = self._status
        rejection = self._validate_common_action(action)
        if rejection is not None:
            return self._rejected(action, status_before, rejection)

        if action.action_type is ActionType.REVEAL:
            return self._apply_reveal(action, status_before)
        if action.action_type is ActionType.FLAG:
            return self._apply_flag(action, status_before)
        if action.action_type is ActionType.UNFLAG:
            return self._apply_unflag(action, status_before)
        if action.action_type is ActionType.CHORD:
            return self._apply_chord(action, status_before)
        return self._rejected(action, status_before, "unsupported_action")

    def public_state(self) -> PublicGameState:
        """Build an immutable snapshot without hidden mine information."""
        rows = tuple(
            tuple(
                self._public_cell(Position(row, column))
                for column in range(self._difficulty.columns)
            )
            for row in range(self._difficulty.rows)
        )
        return PublicGameState(
            rows=self._difficulty.rows,
            columns=self._difficulty.columns,
            mine_count=self._difficulty.mines,
            remaining_mines=self.remaining_mines,
            flag_count=self._flag_count,
            revealed_safe_count=self._revealed_safe_count,
            status=self._status,
            initialized=self._initialized,
            cells=rows,
        )

    def _validate_common_action(self, action: Action) -> str | None:
        if self._status in {GameStatus.WON, GameStatus.LOST}:
            return "game_finished"
        if not self._in_bounds(action.position):
            return "position_out_of_bounds"
        return None

    def _apply_reveal(self, action: Action, status_before: GameStatus) -> ActionResult:
        cell = self._cell(action.position)
        if cell.state is CellState.FLAGGED:
            return self._rejected(action, status_before, "cell_flagged")
        if cell.state is CellState.REVEALED:
            return self._rejected(action, status_before, "cell_already_revealed")

        if not self._initialized:
            self._place_mines(action.position)
            self._status = GameStatus.ACTIVE

        changed: set[Position] = set()
        exploded = self._reveal_from(action.position, changed)
        if exploded is not None:
            self._status = GameStatus.LOST
        else:
            self._update_win_status()
        return self._accepted(action, status_before, changed, exploded=exploded)

    def _apply_flag(self, action: Action, status_before: GameStatus) -> ActionResult:
        cell = self._cell(action.position)
        if cell.state is CellState.REVEALED:
            return self._rejected(action, status_before, "cell_already_revealed")
        if cell.state is CellState.FLAGGED:
            return self._rejected(action, status_before, "cell_already_flagged")

        cell.state = CellState.FLAGGED
        self._flag_count += 1
        return self._accepted(action, status_before, {action.position})

    def _apply_unflag(self, action: Action, status_before: GameStatus) -> ActionResult:
        cell = self._cell(action.position)
        if cell.state is not CellState.FLAGGED:
            return self._rejected(action, status_before, "cell_not_flagged")

        cell.state = CellState.HIDDEN
        self._flag_count -= 1
        return self._accepted(action, status_before, {action.position})

    def _apply_chord(self, action: Action, status_before: GameStatus) -> ActionResult:
        cell = self._cell(action.position)
        if cell.state is not CellState.REVEALED:
            return self._rejected(action, status_before, "cell_not_revealed")
        if cell.adjacent_mines == 0:
            return self._rejected(action, status_before, "cell_has_no_adjacent_mines")

        neighbors = tuple(self._neighbors(action.position))
        flag_count = sum(self._cell(position).state is CellState.FLAGGED for position in neighbors)
        if flag_count != cell.adjacent_mines:
            return self._rejected(action, status_before, "adjacent_flags_do_not_match")

        candidates = [
            position for position in neighbors if self._cell(position).state is CellState.HIDDEN
        ]
        if not candidates:
            return self._rejected(action, status_before, "no_hidden_neighbors")

        changed: set[Position] = set()
        exploded: Position | None = None
        for position in candidates:
            exploded = self._reveal_from(position, changed)
            if exploded is not None:
                self._status = GameStatus.LOST
                break

        if exploded is None:
            self._update_win_status()
        return self._accepted(action, status_before, changed, exploded=exploded)

    def _place_mines(self, first_reveal: Position) -> None:
        preferred_safe = {first_reveal, *self._neighbors(first_reveal)}
        all_positions = [
            Position(row, column)
            for row in range(self._difficulty.rows)
            for column in range(self._difficulty.columns)
        ]
        candidates = [position for position in all_positions if position not in preferred_safe]
        if len(candidates) < self._difficulty.mines:
            candidates = [position for position in all_positions if position != first_reveal]

        self._mine_positions = set(self._random.sample(candidates, self._difficulty.mines))
        for position in self._mine_positions:
            self._cell(position).has_mine = True
        for position in all_positions:
            cell = self._cell(position)
            if not cell.has_mine:
                cell.adjacent_mines = sum(
                    self._cell(neighbor).has_mine for neighbor in self._neighbors(position)
                )
        self._initialized = True

    def _reveal_from(self, start: Position, changed: set[Position]) -> Position | None:
        start_cell = self._cell(start)
        if start_cell.has_mine:
            start_cell.state = CellState.REVEALED
            changed.add(start)
            return start

        queue: deque[Position] = deque([start])
        queued = {start}
        while queue:
            position = queue.popleft()
            cell = self._cell(position)
            if cell.state is not CellState.HIDDEN or cell.has_mine:
                continue

            cell.state = CellState.REVEALED
            self._revealed_safe_count += 1
            changed.add(position)
            if cell.adjacent_mines != 0:
                continue

            for neighbor in self._neighbors(position):
                neighbor_cell = self._cell(neighbor)
                if (
                    neighbor not in queued
                    and neighbor_cell.state is CellState.HIDDEN
                    and not neighbor_cell.has_mine
                ):
                    queued.add(neighbor)
                    queue.append(neighbor)
        return None

    def _update_win_status(self) -> None:
        safe_cell_count = self._difficulty.rows * self._difficulty.columns - self._difficulty.mines
        if self._revealed_safe_count == safe_cell_count:
            self._status = GameStatus.WON

    def _public_cell(self, position: Position) -> PublicCell:
        cell = self._cell(position)
        adjacent_mines = (
            cell.adjacent_mines if cell.state is CellState.REVEALED and not cell.has_mine else None
        )
        terminal_has_mine = cell.has_mine if self._status is GameStatus.LOST else None
        return PublicCell(
            position=position,
            state=cell.state,
            adjacent_mines=adjacent_mines,
            terminal_has_mine=terminal_has_mine,
        )

    def _neighbors(self, position: Position) -> Iterator[Position]:
        for row_offset in (-1, 0, 1):
            for column_offset in (-1, 0, 1):
                if row_offset == 0 and column_offset == 0:
                    continue
                neighbor = Position(
                    position.row + row_offset,
                    position.column + column_offset,
                )
                if self._in_bounds(neighbor):
                    yield neighbor

    def _in_bounds(self, position: Position) -> bool:
        return (
            0 <= position.row < self._difficulty.rows
            and 0 <= position.column < self._difficulty.columns
        )

    def _cell(self, position: Position) -> Cell:
        return self._cells[position.row][position.column]

    def _accepted(
        self,
        action: Action,
        status_before: GameStatus,
        changed: set[Position],
        *,
        exploded: Position | None = None,
    ) -> ActionResult:
        return ActionResult(
            accepted=True,
            action=action,
            changed=tuple(sorted(changed)),
            status_before=status_before,
            status_after=self._status,
            exploded=exploded,
        )

    def _rejected(
        self,
        action: Action,
        status_before: GameStatus,
        reason: str,
    ) -> ActionResult:
        return ActionResult(
            accepted=False,
            action=action,
            changed=(),
            status_before=status_before,
            status_after=self._status,
            reason=reason,
        )
