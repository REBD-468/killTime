"""Mine probabilities from the visible board: a fast local estimate and an exact solver."""

from collections import OrderedDict
from collections.abc import Iterator
from dataclasses import dataclass
from math import comb
from time import perf_counter

from minesweeper.ai.interface import CancellationToken
from minesweeper.ai.logic_agent import Deduction, neighbors_of
from minesweeper.core import CellState, Position, PublicGameState

# Mine count -> (number of layouts, for each group the mines it holds summed over the layouts).
Distribution = dict[int, tuple[int, tuple[int, ...]]]
# Group sizes, and for each constraint its mine count and the indexes of its groups.
ComponentShape = tuple[tuple[int, ...], tuple[tuple[int, tuple[int, ...]], ...]]


@dataclass(frozen=True, slots=True)
class Analysis:
    """Mine probability of every undecided cell, and what computing it took."""

    probabilities: dict[Position, float]
    exact: bool
    states: int
    elapsed_ms: float


@dataclass(frozen=True, slots=True)
class _Problem:
    """Numbers reduced to "exactly N mines among these undecided cells"."""

    constraints: tuple[tuple[int, frozenset[Position]], ...]
    frontier: frozenset[Position]
    interior: tuple[Position, ...]
    mines_left: int


@dataclass(frozen=True, slots=True)
class _Component:
    """Cells linked by shared numbers. A group's cells see the same numbers."""

    groups: tuple[tuple[Position, ...], ...]
    shape: ComponentShape


class _LimitReached(Exception):
    pass


def local_risks(state: PublicGameState, known: Deduction) -> dict[Position, float]:
    """Estimate each risk from single numbers, without combining them."""
    return _local_risks(_build_problem(state, known))


class ProbabilitySolver:
    """Count every mine layout consistent with the numbers and the total mine count.

    Independent components are counted separately and combined through the total. A component
    that exceeds the state or time limit falls back to the local estimate.
    """

    CACHE_SIZE = 256

    def __init__(self, *, max_states: int = 200_000) -> None:
        self._max_states = max_states
        self._cache: OrderedDict[ComponentShape, Distribution] = OrderedDict()

    def analyze(
        self,
        state: PublicGameState,
        known: Deduction,
        token: CancellationToken,
        *,
        time_limit: float | None = None,
    ) -> Analysis:
        started = perf_counter()
        budget = _Budget(token, None if time_limit is None else started + time_limit)
        problem = _build_problem(state, known)
        solved: list[tuple[_Component, Distribution]] = []
        estimated: list[Position] = []
        for component in _split(problem.constraints):
            try:
                solved.append((component, self._count(component.shape, budget)))
            except _LimitReached:
                estimated.extend(cell for group in component.groups for cell in group)

        probabilities: dict[Position, float] = {}
        mines_left = problem.mines_left
        if estimated:
            risks = _local_risks(problem)
            probabilities = {cell: risks[cell] for cell in estimated}
            mines_left -= round(sum(probabilities.values()))
        combined = _combine(solved, problem.interior, mines_left)
        if combined is None:  # Contradictory numbers, or estimates that left no valid total.
            probabilities = _local_risks(problem)
        else:
            probabilities |= combined
        return Analysis(
            probabilities,
            exact=not estimated and combined is not None,
            states=budget.states,
            elapsed_ms=(perf_counter() - started) * 1000,
        )

    def _count(self, shape: ComponentShape, budget: "_Budget") -> Distribution:
        cached = self._cache.get(shape)
        if cached is not None:
            self._cache.move_to_end(shape)
            return cached
        result = _count_layouts(shape, budget, self._max_states)
        self._cache[shape] = result
        if len(self._cache) > self.CACHE_SIZE:
            self._cache.popitem(last=False)
        return result


class _Budget:
    """Work done by one analysis, and when it must stop."""

    def __init__(self, token: CancellationToken, deadline: float | None) -> None:
        self.states = 0
        self._token = token
        self._deadline = deadline

    def spend(self) -> None:
        self.states += 1
        if self.states % 128 == 1 and (
            self._token.cancelled
            or (self._deadline is not None and perf_counter() >= self._deadline)
        ):
            raise _LimitReached


def _build_problem(state: PublicGameState, known: Deduction) -> _Problem:
    undecided = {
        cell.position
        for row in state.cells
        for cell in row
        if cell.state is CellState.HIDDEN
        and cell.position not in known.safe
        and cell.position not in known.mines
    }
    constraints: dict[frozenset[Position], int] = {}
    for row in state.cells:
        for cell in row:
            if not cell.adjacent_mines:
                continue
            missing = cell.adjacent_mines
            unknown = []
            for neighbor in neighbors_of(state, cell.position):
                if neighbor.position in undecided:
                    unknown.append(neighbor.position)
                elif neighbor.state is CellState.FLAGGED or neighbor.position in known.mines:
                    missing -= 1
            if unknown and 0 <= missing <= len(unknown):
                constraints[frozenset(unknown)] = missing
    frontier = frozenset().union(*constraints)
    return _Problem(
        tuple((mines, cells) for cells, mines in constraints.items()),
        frontier,
        tuple(sorted(undecided - frontier)),
        state.mine_count - state.flag_count - len(known.mines),
    )


def _local_risks(problem: _Problem) -> dict[Position, float]:
    risks: dict[Position, float] = {}
    for mines, cells in problem.constraints:
        for cell in cells:
            risks[cell] = max(risks.get(cell, 0.0), mines / len(cells))
    if problem.interior:
        density = (problem.mines_left - sum(risks.values())) / len(problem.interior)
        risks |= dict.fromkeys(problem.interior, min(1.0, max(0.0, density)))
    return risks


def _split(constraints: tuple[tuple[int, frozenset[Position]], ...]) -> Iterator[_Component]:
    """Yield independent components, ordering cells so that numbers are settled early."""
    numbers_of: dict[Position, list[int]] = {}
    for index, (_, cells) in enumerate(constraints):
        for cell in cells:
            numbers_of.setdefault(cell, []).append(index)

    visited: set[int] = set()
    for start in range(len(constraints)):
        if start in visited:
            continue
        visited.add(start)
        order = [start]
        groups: dict[tuple[int, ...], list[Position]] = {}
        seen: set[Position] = set()
        for index in order:  # Grows while iterating: breadth-first over linked numbers.
            for cell in sorted(constraints[index][1] - seen):
                seen.add(cell)
                groups.setdefault(tuple(numbers_of[cell]), []).append(cell)
                for linked in numbers_of[cell]:
                    if linked not in visited:
                        visited.add(linked)
                        order.append(linked)
        members = list(groups)
        shape = (
            tuple(len(groups[key]) for key in members),
            tuple(
                (constraints[index][0], tuple(i for i, key in enumerate(members) if index in key))
                for index in order
            ),
        )
        yield _Component(tuple(tuple(groups[key]) for key in members), shape)


def _count_layouts(shape: ComponentShape, budget: _Budget, max_states: int) -> Distribution:
    """Backtrack over the groups, merging branches that leave the same open demands."""
    sizes, constraints = shape
    numbers_of = [
        tuple(c for c, (_, members) in enumerate(constraints) if group in members)
        for group in range(len(sizes))
    ]
    # Cells still unassigned per constraint once the groups before ``group`` are placed.
    room = [
        tuple(sum(sizes[i] for i in members if i >= group) for _, members in constraints)
        for group in range(len(sizes) + 1)
    ]
    memo: dict[tuple[int, tuple[int, ...]], Distribution] = {}

    def visit(group: int, demand: tuple[int, ...]) -> Distribution:
        if group == len(sizes):
            return {0: (1, ())}
        key = (group, demand)
        if key in memo:
            return memo[key]
        budget.spend()
        if len(memo) >= max_states:
            raise _LimitReached
        touched = numbers_of[group]
        low = max(0, *(demand[c] - room[group + 1][c] for c in touched))
        high = min(sizes[group], *(demand[c] for c in touched))
        totals: dict[int, list[int]] = {}
        for mines in range(low, high + 1):
            remaining = list(demand)
            for c in touched:
                remaining[c] -= mines
            ways = comb(sizes[group], mines)
            for rest, (count, held) in visit(group + 1, tuple(remaining)).items():
                entry = totals.setdefault(mines + rest, [0] * (len(held) + 2))
                entry[0] += ways * count
                entry[1] += ways * count * mines
                for i, value in enumerate(held, 2):
                    entry[i] += ways * value
        result = {mines: (entry[0], tuple(entry[1:])) for mines, entry in totals.items()}
        memo[key] = result
        return result

    return visit(0, tuple(mines for mines, _ in constraints))


def _combine(
    solved: list[tuple[_Component, Distribution]],
    interior: tuple[Position, ...],
    mines_left: int,
) -> dict[Position, float] | None:
    """Weight component layouts by the ways to place the other mines; ``None`` if impossible."""
    counts = [{m: ways for m, (ways, _) in distribution.items()} for _, distribution in solved]
    before = [{0: 1}]
    for count in counts:
        before.append(_convolve(before[-1], count))
    # Ways to complete everything after a component, by mines still to place.
    after = {left: comb(len(interior), left) for left in range(min(mines_left, len(interior)) + 1)}
    total = sum(ways * after.get(mines_left - m, 0) for m, ways in before[-1].items())
    if not total:
        return None

    probabilities: dict[Position, float] = {}
    if interior:
        expected = sum(
            ways * after.get(mines_left - m, 0) * (mines_left - m) for m, ways in before[-1].items()
        )
        probabilities = dict.fromkeys(interior, expected / (total * len(interior)))
    for index in range(len(solved) - 1, -1, -1):
        component, distribution = solved[index]
        weights = {
            m: sum(ways * after.get(mines_left - m - b, 0) for b, ways in before[index].items())
            for m in distribution
        }
        for i, cells in enumerate(component.groups):
            held = sum(weights[m] * sums[i] for m, (_, sums) in distribution.items())
            probabilities |= dict.fromkeys(cells, held / (total * len(cells)))
        after = _convolve(after, counts[index])
    return probabilities


def _convolve(left: dict[int, int], right: dict[int, int]) -> dict[int, int]:
    result: dict[int, int] = {}
    for a, x in left.items():
        for b, y in right.items():
            result[a + b] = result.get(a + b, 0) + x * y
    return result
