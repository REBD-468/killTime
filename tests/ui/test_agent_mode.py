from collections.abc import Callable
from pathlib import Path
from threading import get_ident
from time import monotonic, sleep

import pytest
from PySide6.QtCore import QElapsedTimer, Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QPushButton, QSlider

from minesweeper.ai import Action, ActionType, AgentDecision, LogicAgent, RandomAgent
from minesweeper.core import (
    BEGINNER,
    INTERMEDIATE,
    Difficulty,
    GameStatus,
    MinesweeperGame,
    Position,
)
from minesweeper.persistence import JsonAppRepository
from minesweeper.ui.agent_controller import (
    AgentController,
    AgentRunState,
    InlineExecutor,
    ThreadedExecutor,
)
from minesweeper.ui.main_window import MainWindow


class StubAgent:
    name = "stub"

    def __init__(self, choose: Callable) -> None:
        self._choose = choose

    def start_game(self, info) -> None:
        self.info = info

    def choose_action(self, state, token):
        return self._choose(state, token)


class RecordingNotifier:
    def __init__(self) -> None:
        self.results: list[tuple[str, str]] = []

    def show_result(self, parent, title: str, message: str) -> None:
        self.results.append((title, message))

    def show_records(self, parent, records) -> None: ...


def wait_until(condition: Callable[[], bool], timeout_ms: int = 5000) -> None:
    clock = QElapsedTimer()
    clock.start()
    while not condition():
        assert clock.elapsed() < timeout_ms, "condition was not met in time"
        QTest.qWait(5)


def reveal(row: int, column: int) -> AgentDecision:
    return AgentDecision(Action(ActionType.REVEAL, Position(row, column)))


def make_controller(agent, *, game: MinesweeperGame | None = None, **options):
    game = game or MinesweeperGame(BEGINNER, seed=1)
    options.setdefault("interval_ms", 0)
    return game, AgentController(lambda: agent, game.public_state, game.apply_action, **options)


@pytest.fixture
def window(application, tmp_path: Path) -> MainWindow:
    window = MainWindow(
        BEGINNER,
        game_factory=lambda difficulty: MinesweeperGame(difficulty, seed=1),
        repository=JsonAppRepository(tmp_path / "settings.json"),
        notifier=RecordingNotifier(),
        agent_factory=lambda: RandomAgent(2),
        agent_executor=InlineExecutor(),
    )
    window.set_sound_enabled(False)
    window.show()
    yield window
    window.close()


@pytest.mark.parametrize("threaded", [False, True])
def test_random_agent_runs_to_the_end(application, threaded: bool) -> None:
    executor = ThreadedExecutor() if threaded else None
    game, controller = make_controller(RandomAgent(4), executor=executor)
    controller.start()
    wait_until(lambda: controller.state is AgentRunState.FINISHED)
    assert game.status in {GameStatus.WON, GameStatus.LOST}
    assert controller.action_count > 0
    assert controller.rejections == ()


def test_pause_resume_and_stop_preserve_game_state(application) -> None:
    game, controller = make_controller(RandomAgent(4), interval_ms=30)
    controller.start()
    wait_until(lambda: controller.action_count == 1)
    controller.pause()
    frozen = game.public_state()
    QTest.qWait(80)
    assert controller.state is AgentRunState.PAUSED
    assert game.public_state() == frozen

    controller.start()
    wait_until(lambda: controller.action_count >= 2)
    controller.stop()
    frozen = game.public_state()
    controller.start()
    controller.step()
    QTest.qWait(80)
    assert controller.state is AgentRunState.STOPPED
    assert game.public_state() == frozen


def test_step_plays_exactly_one_action(application) -> None:
    _, controller = make_controller(RandomAgent(4))
    controller.step()
    QTest.qWait(30)
    assert controller.action_count == 1
    assert controller.state is AgentRunState.PAUSED


def test_speed_change_applies_to_the_waiting_turn(application) -> None:
    _, controller = make_controller(RandomAgent(4), interval_ms=60_000)
    controller.start()
    wait_until(lambda: controller.action_count == 1)
    controller.set_interval(0)
    wait_until(lambda: controller.action_count >= 2)


@pytest.mark.parametrize(
    "decision",
    [reveal(99, 0), AgentDecision("reveal"), None, "nonsense"],  # type: ignore[arg-type]
)
def test_illegal_actions_are_rejected_recorded_and_bounded(application, decision) -> None:
    game, controller = make_controller(StubAgent(lambda state, token: decision))
    before = game.public_state()
    controller.start()
    wait_until(lambda: controller.state is AgentRunState.FAILED)
    assert len(controller.rejections) == controller.MAX_CONSECUTIVE_REJECTIONS
    assert game.public_state() == before


def test_agent_exception_and_giving_up_end_the_run(application) -> None:
    def crash(state, token):
        raise RuntimeError("boom")

    _, controller = make_controller(StubAgent(crash))
    controller.start()
    wait_until(lambda: controller.state is AgentRunState.FAILED)
    assert controller.message == "AI 运行出错"

    _, controller = make_controller(StubAgent(lambda state, token: AgentDecision(None, "放弃")))
    controller.start()
    wait_until(lambda: controller.state is AgentRunState.FAILED)
    assert controller.message == "放弃"


def slow_choice(state, token) -> AgentDecision:
    limit = monotonic() + 3
    while not token.cancelled and monotonic() < limit:
        sleep(0.002)
    return reveal(0, 0)


def test_worker_agent_times_out_without_blocking_or_moving(application) -> None:
    ticks: list[int] = []
    heartbeat = QTimer()
    heartbeat.timeout.connect(lambda: ticks.append(1))
    heartbeat.start(5)
    game, controller = make_controller(
        StubAgent(slow_choice), executor=ThreadedExecutor(), timeout_ms=150
    )
    controller.start()
    wait_until(lambda: controller.state is AgentRunState.FAILED)
    QTest.qWait(30)
    assert controller.message == "AI 思考超时"
    assert len(ticks) >= 5
    assert game.status is GameStatus.READY


def test_pausing_discards_the_decision_in_flight(application) -> None:
    game, controller = make_controller(StubAgent(slow_choice), executor=ThreadedExecutor())
    controller.start()
    QTest.qWait(30)
    controller.pause()
    QTest.qWait(50)
    assert controller.state is AgentRunState.PAUSED
    assert controller.action_count == 0
    assert game.status is GameStatus.READY


def test_worker_results_are_applied_on_the_main_thread(application) -> None:
    game = MinesweeperGame(BEGINNER, seed=1)
    decided: list[int] = []
    applied: list[int] = []

    def choose(state, token):
        decided.append(get_ident())
        return reveal(0, 0)

    def apply(action):
        applied.append(get_ident())
        return game.apply_action(action)

    controller = AgentController(
        lambda: StubAgent(choose), game.public_state, apply, executor=ThreadedExecutor()
    )
    controller.step()
    wait_until(lambda: controller.action_count == 1)
    assert applied == [get_ident()]
    assert decided != applied


def test_watch_mode_plays_a_game_without_touching_player_records(window: MainWindow) -> None:
    plain_height = window.height()
    window._watch_action.trigger()
    assert window.watching_agent and window.agent_panel.isVisible()
    assert window.height() > plain_height
    assert window.agent_panel.status_text == "AI 状态:准备就绪"

    window.findChild(QSlider, "agentSpeed").setValue(5)
    assert window.agent_controller.interval_ms == 50
    toggle = window.findChild(QPushButton, "agentToggle")
    QTest.mouseClick(toggle, Qt.MouseButton.LeftButton)
    wait_until(lambda: window.agent_controller.state is AgentRunState.FINISHED)

    assert window.game.status in {GameStatus.WON, GameStatus.LOST}
    assert not window.timer_active
    assert window.agent_panel.action_text.startswith("第 ")
    assert window._notifier.results == []
    assert window._repository.all_best_times() == {}

    QTest.mouseClick(toggle, Qt.MouseButton.LeftButton)
    assert window.agent_controller.state is AgentRunState.RUNNING

    window._watch_action.trigger()
    assert not window.watching_agent
    assert window.game.status is GameStatus.READY
    assert window.height() == plain_height


def test_agent_win_does_not_become_a_player_record(window: MainWindow) -> None:
    window.select_difficulty(Difficulty(1, 2, 1))
    window.set_watching_agent(True)
    window.agent_controller.step()
    assert window.game.status is GameStatus.WON
    assert window.agent_panel.status_text == "AI 状态:胜利"
    assert window._repository.best_time(window.difficulty) is None
    assert window._notifier.results == []


def test_watch_mode_blocks_player_input(window: MainWindow) -> None:
    window.set_watching_agent(True)
    before = window.game.public_state()
    button = window.board.button_at(Position(0, 0))
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    QTest.mouseClick(button, Qt.MouseButton.RightButton)
    assert window.game.public_state() == before


def test_watch_mode_keys_pause_clock_and_reset(window: MainWindow) -> None:
    window.set_watching_agent(True)
    window.agent_controller.set_interval(60_000)
    window.agent_controller.start()
    wait_until(lambda: window.agent_controller.action_count == 1)
    assert window.timer_active

    QTest.keyClick(window, Qt.Key.Key_P)
    assert window.agent_controller.state is AgentRunState.PAUSED
    assert not window.timer_active
    assert window.board.isVisible()
    QTest.keyClick(window, Qt.Key.Key_P)
    assert window.agent_controller.state is AgentRunState.RUNNING
    assert window.timer_active

    QTest.keyClick(window, Qt.Key.Key_F2)
    assert window.agent_controller.state is AgentRunState.IDLE
    assert window.game.status is GameStatus.READY
    assert not window.timer_active


def test_changing_difficulty_while_running_resets_the_agent(window: MainWindow) -> None:
    window.set_watching_agent(True)
    window.agent_controller.start()
    window.select_difficulty(INTERMEDIATE)
    assert window.agent_controller.state is AgentRunState.IDLE
    assert window.game.status is GameStatus.READY
    window.agent_controller.step()
    assert window.agent_controller.action_count == 1


def test_needing_a_guess_ends_the_run_without_failing(application) -> None:
    decision = AgentDecision(None, "没有可确定的格子", needs_guess=True)
    game, controller = make_controller(StubAgent(lambda state, token: decision))
    controller.start()
    wait_until(lambda: controller.state is AgentRunState.NEEDS_GUESS)
    assert controller.message == "没有可确定的格子"
    assert game.status is GameStatus.READY


def test_logic_agent_shows_its_rule_and_target(window: MainWindow) -> None:
    window.select_agent(LogicAgent)
    window.set_watching_agent(True)
    window.agent_controller.step()
    target = Position(4, 4)
    assert window.board.highlighted == target
    assert window.board.HIGHLIGHT_COLOR in window.board.button_at(target).styleSheet()
    assert window.agent_panel.reason_text.startswith("开局")

    window.agent_controller.step()
    assert window.board.highlighted != target
    assert window.board.HIGHLIGHT_COLOR not in window.board.button_at(target).styleSheet()
    assert "规则" in window.agent_panel.reason_text

    window.reset_game()
    assert window.board.highlighted is None
    assert window.agent_panel.reason_text == ""


def test_window_reports_when_the_logic_agent_must_guess(window: MainWindow) -> None:
    window.select_agent(LogicAgent)
    window.select_difficulty(Difficulty(1, 3, 1))
    window._game_factory = lambda difficulty: MinesweeperGame(difficulty, seed=1)
    window.set_watching_agent(True)
    window.agent_controller.step()
    window.agent_controller.step()
    assert window.agent_controller.state is AgentRunState.NEEDS_GUESS
    assert window.agent_panel.status_text.startswith("AI 状态:需要猜测")
    assert window.findChild(QPushButton, "agentToggle").text() == "再来一局"
    assert not window.timer_active


def test_agent_menu_switches_players_and_restarts(window: MainWindow) -> None:
    window.set_watching_agent(True)
    window.agent_controller.step()
    actions = {action.text(): action for action in window.findChildren(QAction)}
    actions["逻辑 AI(不猜测)"].trigger()
    assert actions["逻辑 AI(不猜测)"].isChecked() and not actions["随机 AI"].isChecked()
    assert window.game.status is GameStatus.READY
    window.agent_controller.step()
    assert window.agent_panel.reason_text.startswith("开局")


def test_window_runs_the_expert_agent_on_a_worker_by_default(application, tmp_path: Path) -> None:
    window = MainWindow(
        BEGINNER,
        game_factory=lambda difficulty: MinesweeperGame(difficulty, seed=1),
        repository=JsonAppRepository(tmp_path / "settings.json"),
        notifier=RecordingNotifier(),
    )
    window.set_sound_enabled(False)
    actions = {action.text(): action for action in window.findChildren(QAction)}
    actions["0.2 秒"].trigger()
    actions["专家 AI"].trigger()
    window.set_watching_agent(True)
    window.agent_controller.set_interval(0)
    window.agent_controller.start()
    assert window.agent_controller.action_count == 0
    wait_until(lambda: window.agent_controller.state is AgentRunState.FINISHED)
    assert window.agent_controller._agent._time_limit == 0.2
    assert window.agent_controller.rejections == ()
    window.close()


def test_closing_the_window_cancels_a_thinking_agent(application, tmp_path: Path) -> None:
    window = MainWindow(
        BEGINNER,
        repository=JsonAppRepository(tmp_path / "settings.json"),
        agent_factory=lambda: StubAgent(slow_choice),
    )
    window.show()
    window.set_watching_agent(True)
    window.agent_controller.start()
    QTest.qWait(30)
    clock = QElapsedTimer()
    clock.start()
    window.close()
    assert clock.elapsed() < 1000
    assert window._threaded_executor.wait(0)
    QTest.qWait(20)
    assert window.game.status is GameStatus.READY
