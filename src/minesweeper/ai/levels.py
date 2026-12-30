"""Agents of increasing strength that always finish the game, guessing when they must."""

import logging
from collections.abc import Callable, Mapping
from random import Random
from types import MappingProxyType

from minesweeper.ai.interface import (
    AgentDecision,
    CancellationToken,
    GameInfo,
    MinesweeperAgent,
)
from minesweeper.ai.logic_agent import (
    Deduction,
    certain_decision,
    deduce,
    neighbors_of,
    opening_decision,
)
from minesweeper.ai.probability import Analysis, ProbabilitySolver, local_risks
from minesweeper.core import Action, ActionType, CellState, Position, PublicGameState

logger = logging.getLogger(__name__)


class EasyAgent:
    """Avoid cells that a number proves mined, but otherwise reveal at random."""

    def __init__(self, seed: int | None = None) -> None:
        self._random = Random(seed)

    @property
    def name(self) -> str:
        return "简单 AI"

    def start_game(self, info: GameInfo) -> None:
        """No per-game state."""

    def choose_action(self, state: PublicGameState, token: CancellationToken) -> AgentDecision:
        if not state.initialized:
            return opening_decision(state)
        return _random_reveal(state, deduce(state, token), self._random)


class NormalAgent:
    """Use every single-number rule, then guess at random."""

    def __init__(self, seed: int | None = None) -> None:
        self._random = Random(seed)

    @property
    def name(self) -> str:
        return "普通 AI"

    def start_game(self, info: GameInfo) -> None:
        """No per-game state."""

    def choose_action(self, state: PublicGameState, token: CancellationToken) -> AgentDecision:
        if not state.initialized:
            return opening_decision(state)
        known = deduce(state, token)
        return certain_decision(known) or _random_reveal(state, known, self._random)


class HardAgent:
    """Use every single-number rule, then guess by the local risk estimate."""

    @property
    def name(self) -> str:
        return "困难 AI"

    def start_game(self, info: GameInfo) -> None:
        """No per-game state."""

    def choose_action(self, state: PublicGameState, token: CancellationToken) -> AgentDecision:
        if not state.initialized:
            return opening_decision(state)
        known = deduce(state, token)
        return certain_decision(known) or _lowest_risk(state, local_risks(state, known), "局部估算")


class ExpertAgent:
    """Combine all numbers with the total mine count and take the lowest exact risk.

    ``time_limit`` bounds the solver, in seconds; past it the local estimate fills in.
    """

    def __init__(self, *, time_limit: float = 1.0, max_states: int = 200_000) -> None:
        self._time_limit = time_limit
        self._solver = ProbabilitySolver(max_states=max_states)
        self.last_analysis: Analysis | None = None

    @property
    def name(self) -> str:
        return "专家 AI"

    def start_game(self, info: GameInfo) -> None:
        self.last_analysis = None

    def choose_action(self, state: PublicGameState, token: CancellationToken) -> AgentDecision:
        if not state.initialized:
            return opening_decision(state)
        known = deduce(state, token)
        certain = certain_decision(known)
        if certain is not None:
            return certain

        analysis = self._solver.analyze(state, known, token, time_limit=self._time_limit)
        self.last_analysis = analysis
        logger.debug(
            "Solved in %.1f ms with %d states, exact=%s",
            analysis.elapsed_ms,
            analysis.states,
            analysis.exact,
        )
        risks = analysis.probabilities
        if not analysis.exact:
            return _lowest_risk(state, risks, "超限估算")
        proven = Deduction(
            {cell: "约束求解:所有可能布局中都安全" for cell, risk in risks.items() if risk == 0},
            {cell: "约束求解:所有可能布局中都是雷" for cell, risk in risks.items() if risk == 1},
        )
        return certain_decision(proven) or _lowest_risk(state, risks, "全局概率")


# Opponents by display name. Each builder takes the thinking limit in seconds.
AGENT_LEVELS: Mapping[str, Callable[[float], MinesweeperAgent]] = MappingProxyType(
    {
        "简单": lambda think_seconds: EasyAgent(),
        "普通": lambda think_seconds: NormalAgent(),
        "困难": lambda think_seconds: HardAgent(),
        "专家": lambda think_seconds: ExpertAgent(time_limit=think_seconds),
    }
)


def _random_reveal(state: PublicGameState, known: Deduction, random: Random) -> AgentDecision:
    candidates = [
        cell.position
        for row in state.cells
        for cell in row
        if cell.state is CellState.HIDDEN and cell.position not in known.mines
    ]
    if not candidates:
        return AgentDecision(None, "没有可翻开的格子")
    return AgentDecision(
        Action(ActionType.REVEAL, random.choice(candidates)), "猜测:随机选择", guess=True
    )


def _lowest_risk(
    state: PublicGameState, risks: dict[Position, float], method: str
) -> AgentDecision:
    """Pick the safest cell; ties go to the one most likely to open an empty area."""
    if not risks:
        return AgentDecision(None, "没有可翻开的格子")

    def preference(cell: Position) -> tuple[float, int, Position]:
        hidden = sum(n.state is not CellState.REVEALED for n in neighbors_of(state, cell))
        return round(risks[cell], 9), hidden, cell

    position = min(risks, key=preference)
    reason = f"猜测:{method}风险 {risks[position]:.1%},为当前最低"
    return AgentDecision(Action(ActionType.REVEAL, position), reason, guess=True)
