"""Qt execution loop that lets an agent play without blocking the interface."""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum, auto
from typing import Protocol

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, QTimer, Signal, Slot

from minesweeper.ai import (
    AgentDecision,
    CancellationToken,
    GameInfo,
    MinesweeperAgent,
    validate_action,
)
from minesweeper.core import Action, ActionResult, GameStatus, PublicGameState

logger = logging.getLogger(__name__)

# Receives (request id, decision, error); exactly one of the last two is set.
DeliverDecision = Callable[[int, object, Exception | None], None]


class AgentRunState(Enum):
    """Lifecycle of one agent run."""

    IDLE = auto()
    RUNNING = auto()
    PAUSED = auto()
    STOPPED = auto()
    FINISHED = auto()
    NEEDS_GUESS = auto()
    FAILED = auto()


@dataclass(frozen=True, slots=True)
class RejectedDecision:
    """An illegal agent action kept for diagnosis."""

    action: object
    reason: str


class DecisionExecutor(Protocol):
    """Where a decision is computed. ``deliver`` must be called on the Qt main thread."""

    def submit(
        self,
        request_id: int,
        agent: MinesweeperAgent,
        state: PublicGameState,
        token: CancellationToken,
        deliver: DeliverDecision,
    ) -> None: ...


def _decide(
    agent: MinesweeperAgent, state: PublicGameState, token: CancellationToken
) -> tuple[object, Exception | None]:
    try:
        return agent.choose_action(state, token), None
    except Exception as error:
        return None, error


class InlineExecutor:
    """Compute on the main thread; only for agents that answer in well under a frame."""

    def submit(
        self,
        request_id: int,
        agent: MinesweeperAgent,
        state: PublicGameState,
        token: CancellationToken,
        deliver: DeliverDecision,
    ) -> None:
        deliver(request_id, *_decide(agent, state, token))


class _DecisionTask(QRunnable):
    def __init__(self, work: Callable[[], None]) -> None:
        super().__init__()
        self._work = work

    def run(self) -> None:
        self._work()


class ThreadedExecutor(QObject):
    """Compute on one worker thread and deliver through a queued signal to the main thread.

    With a single thread, a cancelled decision ends before the next one starts, so an agent is
    never called concurrently.
    """

    _decided = Signal(int, object, object)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._callbacks: dict[int, DeliverDecision] = {}
        self._decided.connect(self._deliver, Qt.ConnectionType.QueuedConnection)

    def submit(
        self,
        request_id: int,
        agent: MinesweeperAgent,
        state: PublicGameState,
        token: CancellationToken,
        deliver: DeliverDecision,
    ) -> None:
        self._callbacks[request_id] = deliver

        def work() -> None:
            decision, error = _decide(agent, state, token)
            self._decided.emit(request_id, decision, error)

        self._pool.start(_DecisionTask(work))

    def wait(self, timeout_ms: int) -> bool:
        """Wait for cancelled work to end, for example before the window is destroyed."""
        return self._pool.waitForDone(timeout_ms)

    @Slot(int, object, object)
    def _deliver(self, request_id: int, decision: object, error: Exception | None) -> None:
        self._callbacks.pop(request_id)(request_id, decision, error)


class AgentController(QObject):
    """Drive one agent: start, pause, resume, single-step, stop, and speed control."""

    state_changed = Signal(object)  # AgentRunState
    action_applied = Signal(object, object)  # AgentDecision, ActionResult
    action_rejected = Signal(object)  # RejectedDecision

    MAX_CONSECUTIVE_REJECTIONS = 3

    def __init__(
        self,
        agent_factory: Callable[[], MinesweeperAgent],
        read_state: Callable[[], PublicGameState],
        apply_action: Callable[[Action], ActionResult],
        *,
        executor: DecisionExecutor | None = None,
        interval_ms: int = 500,
        timeout_ms: int = 5000,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._agent_factory = agent_factory
        self._read_state = read_state
        self._apply_action = apply_action
        self._executor = executor or InlineExecutor()
        self._interval_ms = interval_ms
        self._timeout_ms = timeout_ms
        self._agent: MinesweeperAgent | None = None
        self._state = AgentRunState.IDLE
        self._message = ""
        self._current_decision: AgentDecision | None = None
        self._action_count = 0
        self._rejections: list[RejectedDecision] = []
        self._consecutive_rejections = 0
        self._request_id = 0
        self._pending: CancellationToken | None = None

        self._turn_timer = QTimer(self)
        self._turn_timer.setSingleShot(True)
        self._turn_timer.timeout.connect(self._request_decision)
        self._deadline_timer = QTimer(self)
        self._deadline_timer.setSingleShot(True)
        self._deadline_timer.timeout.connect(self._handle_timeout)

    @property
    def state(self) -> AgentRunState:
        return self._state

    @property
    def message(self) -> str:
        """Explain a failed run or one that needs a guess; empty otherwise."""
        return self._message

    @property
    def agent(self) -> MinesweeperAgent | None:
        """The agent of the current run, if one has started."""
        return self._agent

    @property
    def current_decision(self) -> AgentDecision | None:
        """The decision behind the action being applied, for use inside ``apply_action``."""
        return self._current_decision

    @property
    def action_count(self) -> int:
        return self._action_count

    @property
    def rejections(self) -> tuple[RejectedDecision, ...]:
        return tuple(self._rejections)

    @property
    def interval_ms(self) -> int:
        return self._interval_ms

    def set_interval(self, interval_ms: int) -> None:
        """Change the delay between actions, including the one currently waiting."""
        if interval_ms < 0:
            raise ValueError("interval cannot be negative")
        self._interval_ms = interval_ms
        if self._turn_timer.isActive():
            self._turn_timer.start(interval_ms)

    def start(self, delay_ms: int = 0) -> None:
        """Start a fresh run or resume a paused one. Ended runs need :meth:`reset` first."""
        if self._state not in {AgentRunState.IDLE, AgentRunState.PAUSED}:
            return
        self._prepare_agent()
        self._set_state(AgentRunState.RUNNING)
        if self._pending is None:
            self._turn_timer.start(delay_ms)

    def pause(self) -> None:
        if self._state is not AgentRunState.RUNNING:
            return
        self._cancel_work()
        self._set_state(AgentRunState.PAUSED)

    def step(self) -> None:
        """Play exactly one action and remain paused."""
        if self._state not in {AgentRunState.IDLE, AgentRunState.PAUSED}:
            return
        self._prepare_agent()
        self._set_state(AgentRunState.PAUSED)
        self._request_decision()

    def stop(self) -> None:
        """End the run, leaving the board as it is."""
        if self._state in {AgentRunState.RUNNING, AgentRunState.PAUSED}:
            self._cancel_work()
            self._set_state(AgentRunState.STOPPED)

    def reset(self) -> None:
        """Forget the run so a new game can start."""
        self._cancel_work()
        self._agent = None
        self._action_count = 0
        self._rejections.clear()
        self._consecutive_rejections = 0
        self._set_state(AgentRunState.IDLE)

    def _prepare_agent(self) -> None:
        if self._agent is None:
            state = self._read_state()
            self._agent = self._agent_factory()
            self._agent.start_game(GameInfo(state.rows, state.columns, state.mine_count))

    def _request_decision(self) -> None:
        if self._pending is not None or self._agent is None:
            return
        state = self._read_state()
        if state.status in {GameStatus.WON, GameStatus.LOST}:
            self._set_state(AgentRunState.FINISHED)
            return
        self._request_id += 1
        self._pending = CancellationToken(self._timeout_ms / 1000)
        self._deadline_timer.start(self._timeout_ms)
        self._executor.submit(
            self._request_id, self._agent, state, self._pending, self._receive_decision
        )

    def _receive_decision(self, request_id: int, decision: object, error: Exception | None) -> None:
        token = self._pending
        if token is None or request_id != self._request_id:
            return  # Cancelled, timed out, or superseded.
        self._pending = None
        self._deadline_timer.stop()

        if token.expired:
            self._fail("AI 思考超时")
        elif error is not None:
            logger.error("Agent raised an exception", exc_info=error)
            self._fail("AI 运行出错")
        elif not isinstance(decision, AgentDecision):
            self._reject(decision, "malformed_decision")
        elif decision.action is None and decision.needs_guess:
            self._set_state(AgentRunState.NEEDS_GUESS, decision.reason)
        elif decision.action is None:
            self._fail(decision.reason or "AI 没有可执行的动作")
        else:
            self._play(decision, decision.action)

    def _play(self, decision: AgentDecision, action: Action) -> None:
        reason = validate_action(self._read_state(), action)
        if reason is not None:
            self._reject(action, reason)
            return
        self._current_decision = decision
        result = self._apply_action(action)
        self._current_decision = None
        if not result.accepted:
            self._reject(action, result.reason or "rejected")
            return
        self._consecutive_rejections = 0
        self._action_count += 1
        self.action_applied.emit(decision, result)
        if result.status_after in {GameStatus.WON, GameStatus.LOST}:
            self._set_state(AgentRunState.FINISHED)
        else:
            self._schedule_next()

    def _reject(self, action: object, reason: str) -> None:
        rejection = RejectedDecision(action, reason)
        logger.warning("Rejected agent action %r: %s", action, reason)
        self._rejections.append(rejection)
        self._consecutive_rejections += 1
        self.action_rejected.emit(rejection)
        if self._consecutive_rejections >= self.MAX_CONSECUTIVE_REJECTIONS:
            self._fail("AI 连续给出非法动作")
        else:
            self._schedule_next()

    def _schedule_next(self) -> None:
        if self._state is AgentRunState.RUNNING:
            self._turn_timer.start(self._interval_ms)

    def _handle_timeout(self) -> None:
        if self._pending is not None:
            self._fail("AI 思考超时")

    def _fail(self, message: str) -> None:
        self._cancel_work()
        self._set_state(AgentRunState.FAILED, message)

    def _cancel_work(self) -> None:
        self._turn_timer.stop()
        self._deadline_timer.stop()
        if self._pending is not None:
            self._pending.cancel()
            self._pending = None

    def _set_state(self, state: AgentRunState, message: str = "") -> None:
        changed = state is not self._state or message != self._message
        self._state = state
        self._message = message
        if changed:
            self.state_changed.emit(state)
