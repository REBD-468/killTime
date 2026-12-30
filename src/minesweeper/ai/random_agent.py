"""Baseline agent that reveals hidden cells at random."""

from random import Random

from minesweeper.ai.interface import AgentDecision, CancellationToken, GameInfo
from minesweeper.core import Action, ActionType, CellState, PublicGameState


class RandomAgent:
    """Reveal a uniformly random hidden cell on every turn."""

    def __init__(self, seed: int | None = None) -> None:
        self._random = Random(seed)

    @property
    def name(self) -> str:
        return "随机 AI"

    def start_game(self, info: GameInfo) -> None:
        """The random agent keeps no per-game state."""

    def choose_action(self, state: PublicGameState, token: CancellationToken) -> AgentDecision:
        hidden = [
            cell.position for row in state.cells for cell in row if cell.state is CellState.HIDDEN
        ]
        if not hidden:
            return AgentDecision(None, "没有可翻开的格子")
        return AgentDecision(
            Action(ActionType.REVEAL, self._random.choice(hidden)), "随机选择", guess=True
        )
