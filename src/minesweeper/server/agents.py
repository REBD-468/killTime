"""Play the agent seats of running matches."""

import asyncio
import logging
from collections.abc import Awaitable, Callable

from minesweeper.ai import AGENT_LEVELS, CancellationToken
from minesweeper.server.matches import AgentSeat, Match, MatchError, MatchManager

logger = logging.getLogger(__name__)

THINK_SECONDS = 1.0


class AgentRunner:
    """Run one task per agent. Agents see only their own public board, like any player."""

    def __init__(self, manager: MatchManager, changed: Callable[[str], Awaitable[None]]) -> None:
        self._manager = manager
        self._changed = changed
        self._tasks: set[asyncio.Task[None]] = set()

    def start(self, match: Match) -> None:
        """Begin playing every agent seat of a match that has just started."""
        for session in list(match.players.values()):
            if session.agent is not None:
                task = asyncio.create_task(
                    self._play(match.match_id, match.round, session.username, session.agent)
                )
                self._tasks.add(task)
                task.add_done_callback(self._tasks.discard)

    async def stop(self) -> None:
        tasks = list(self._tasks)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    async def _play(self, match_id: str, round_number: int, username: str, seat: AgentSeat) -> None:
        try:
            agent = AGENT_LEVELS[seat.level](THINK_SECONDS)
            while True:
                await asyncio.sleep(1 / seat.actions_per_second)
                state = self._manager.agent_turn(match_id, round_number, username)
                if state is None:
                    return
                decision = await asyncio.to_thread(
                    agent.choose_action, state, CancellationToken(THINK_SECONDS * 3)
                )
                # The match may have been reset while the agent was thinking.
                if self._manager.agent_turn(match_id, round_number, username) is None:
                    return
                action = decision.action
                if action is None:
                    raise RuntimeError(f"agent gave up: {decision.reason}")
                self._manager.apply(
                    match_id,
                    username,
                    action.action_type.name,
                    action.position.row,
                    action.position.column,
                )
                await self._changed(match_id)
        except Exception:
            logger.exception("Agent %s failed and leaves the match", username)
            try:
                self._manager.remove_player(match_id, username, username)
            except MatchError:
                return
            await self._changed(match_id)
