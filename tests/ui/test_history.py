from pathlib import Path

import pytest
from PySide6.QtCore import QElapsedTimer, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QComboBox, QPushButton, QSlider

from minesweeper.ai import EasyAgent, LogicAgent
from minesweeper.battle import Side
from minesweeper.core import BEGINNER, CellState, Difficulty, GameStatus, MinesweeperGame, Position
from minesweeper.history import GameMode, HistoryStore, verify_record
from minesweeper.ui.agent_controller import AgentRunState, InlineExecutor
from minesweeper.ui.history_service import HistoryService
from minesweeper.ui.main_window import MainWindow
from minesweeper.ui.replay_window import ReplayWindow
from minesweeper.ui.themes import DARK


class SilentNotifier:
    def __init__(self) -> None:
        self.titles: list[str] = []

    def show_result(self, parent, title: str, message: str) -> None:
        self.titles.append(title)

    def show_records(self, parent, records) -> None: ...


class BrokenStore(HistoryStore):
    def save(self, record) -> None:
        raise OSError("disk full")

    def games(self, mode=None, *, limit=500):
        raise OSError("disk full")


def wait_until(condition, timeout_ms: int = 5000) -> None:
    clock = QElapsedTimer()
    clock.start()
    while not condition():
        assert clock.elapsed() < timeout_ms, "condition was not met in time"
        QTest.qWait(5)


@pytest.fixture
def store(tmp_path: Path) -> HistoryStore:
    return HistoryStore(tmp_path / "history")


def make_window(store: HistoryStore, **options) -> MainWindow:
    options.setdefault("game_factory", lambda difficulty: MinesweeperGame(difficulty, seed=1))
    options.setdefault("agent_executor", InlineExecutor())
    window = MainWindow(
        options.pop("difficulty", BEGINNER),
        notifier=SilentNotifier(),
        history=HistoryService(store),
        **options,
    )
    window.set_sound_enabled(False)
    window.show()
    return window


@pytest.fixture
def window(application, store: HistoryStore) -> MainWindow:
    window = make_window(store, agent_factory=lambda: EasyAgent(2))
    yield window
    window.close()


def win(window: MainWindow) -> None:
    window._reveal(Position(4, 4))
    for row in window.game.public_state().cells:
        for cell in row:
            hidden = window.game.public_state().cell_at(cell.position).state is CellState.HIDDEN
            if hidden and cell.position not in window.game._mine_positions:
                window._reveal(cell.position)
    assert window.game.status is GameStatus.WON


def lose(window: MainWindow) -> None:
    window._toggle_flag(Position(0, 0))
    window._toggle_flag(Position(0, 0))
    window._reveal(Position(4, 4))
    window._reveal(min(window.game._mine_positions))
    assert window.game.status is GameStatus.LOST


def test_finished_player_games_are_saved_and_replayable(
    window: MainWindow, store: HistoryStore
) -> None:
    win(window)
    window.reset_game()
    window._reveal(Position(4, 4))  # Abandoned, so not recorded.
    window.reset_game()
    lose(window)
    window._history.wait(5000)
    games = store.games()
    assert [game.reason for game in games] == ["exploded", "completed"]
    for game in games:
        record = store.load(game.game_id)
        assert record.mode is GameMode.SOLO and record.agent is None
        verify_record(record)
    assert store.statistics().best_streak == 1


def test_default_games_have_a_recorded_random_seed(application, store: HistoryStore) -> None:
    window = make_window(store, game_factory=None)
    seeds = set()
    for _ in range(3):
        lose(window)
        seeds.add(window.game.seed)
        window.reset_game()
    window.close()
    assert len(seeds) == 3 and None not in seeds
    assert {store.load(game.game_id).seed for game in store.games()} == seeds


def test_player_pauses_are_left_out_of_the_record(window: MainWindow, store: HistoryStore) -> None:
    window._reveal(Position(4, 4))
    window.toggle_pause()
    QTest.qWait(300)
    window.toggle_pause()
    window._reveal(min(window.game._mine_positions))
    window._history.wait(5000)
    assert store.games()[0].elapsed < 0.25


def test_watched_games_record_agent_and_guesses(window: MainWindow, store: HistoryStore) -> None:
    window.set_watching_agent(True)
    window.agent_controller.set_interval(0)
    window.agent_controller.start()
    wait_until(lambda: window.agent_controller.state is AgentRunState.FINISHED)
    window._history.wait(5000)
    (game,) = store.games()
    record = store.load(game.game_id)
    assert record.mode is GameMode.WATCH and record.agent.name == "简单"
    assert [entry.guess for entry in record.actions][:2] == [False, True]
    verify_record(record)


def test_logic_agent_that_must_guess_is_recorded_once(application, store: HistoryStore) -> None:
    window = make_window(store, difficulty=Difficulty(1, 3, 1), agent_factory=LogicAgent)
    window.set_watching_agent(True)
    window.agent_controller.step()
    window.agent_controller.step()
    assert window.agent_controller.state is AgentRunState.NEEDS_GUESS
    window.select_theme("dark")
    window.close()
    (game,) = store.games()
    assert game.reason == "needs_guess" and game.winner is None
    verify_record(store.load(game.game_id))


def test_history_window_lists_filters_and_describes_games(
    window: MainWindow, store: HistoryStore
) -> None:
    win(window)
    window.reset_game()
    window._reveal(Position(4, 4))
    window.open_history()
    assert window.paused
    history = window.history_window
    wait_until(lambda: history.games_table.rowCount() == 1)
    assert history.games_table.item(0, 1).text() == "单机"
    assert history.games_table.item(0, 4).text() == "胜利"
    assert history.streak_text == "你的连胜:当前 1,最佳 1"
    assert history.statistics_table.rowCount() == 2
    assert history.statistics_table.item(0, 3).text() == "100.0%"

    replay_button = history.findChild(QPushButton, "historyReplay")
    assert not replay_button.isEnabled()
    history.games_table.selectRow(0)
    wait_until(replay_button.isEnabled)
    assert "种子 1" in history.detail_text and "规则版本" in history.detail_text

    window.toggle_pause()  # New games appear without reopening, and the selection stays.
    window._reveal(min(window.game._mine_positions))
    wait_until(lambda: history.games_table.rowCount() == 2)
    wait_until(replay_button.isEnabled)
    assert "胜利" in history.detail_text

    history.findChild(QComboBox, "historyMode").setCurrentText("人机对战")
    wait_until(lambda: history.games_table.rowCount() == 0)
    assert "还没有记录" in history.status_text
    assert not replay_button.isEnabled()
    window.select_theme("dark")


def test_replay_opens_from_history_and_refuses_altered_records(
    window: MainWindow, store: HistoryStore
) -> None:
    lose(window)
    window.open_history()
    history = window.history_window
    wait_until(lambda: history.games_table.rowCount() == 1)
    history.games_table.selectRow(0)
    wait_until(history.findChild(QPushButton, "historyReplay").isEnabled)
    history.open_replay()
    assert history.replay_window.isVisible()
    window.close()
    assert history.replay_window is None and not history.isVisible()

    object.__setattr__(history._record, "seed", 2)
    history.open_replay()
    assert history.replay_window is None
    assert "无法回放" in history.status_text


@pytest.fixture
def replay(window: MainWindow, store: HistoryStore) -> ReplayWindow:
    lose(window)
    window._history.wait(5000)
    replay = ReplayWindow(store.load(store.games()[0].game_id), theme=DARK)
    replay.show()
    yield replay
    replay.close()


def test_replay_steps_jumps_and_ignores_board_clicks(replay: ReplayWindow) -> None:
    def click(name: str) -> None:
        QTest.mouseClick(replay.findChild(QPushButton, name), Qt.MouseButton.LeftButton)

    assert replay.action_text == "0/4  开局"
    assert not replay.findChild(QPushButton, "replayBack").isEnabled()
    click("replayNext")
    assert "你:插旗 1 行 1 列" in replay.action_text
    click("replayEnd")
    assert replay.action_text.endswith("踩雷")
    assert not replay.findChild(QPushButton, "replayNext").isEnabled()
    board = replay.panel(Side.PLAYER).board
    mine = replay.replay.last_action.action.position
    assert board.cell_state(mine) == "exploded"
    click("replayBack")
    assert replay.replay.position == 3
    assert board.cell_state(mine) == "hidden"
    replay.findChild(QSlider, "replayPosition").setValue(1)
    assert replay.replay.position == 1
    click("replayStart")
    QTest.keyClick(replay, Qt.Key.Key_Right)
    assert replay.replay.position == 1
    assert board.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)


def test_replay_plays_pauses_and_restarts(replay: ReplayWindow) -> None:
    replay.findChild(QComboBox, "replaySpeed").setCurrentText("8 倍速")
    replay.toggle_playing()
    wait_until(lambda: replay.replay.position == 1)
    replay.toggle_playing()
    QTest.qWait(120)
    assert replay.replay.position == 1 and not replay.playing
    replay.toggle_playing()
    wait_until(lambda: replay.replay.position == replay.replay.length)
    assert not replay.playing
    replay.toggle_playing()
    assert replay.playing and replay.replay.position == 0


def test_broken_storage_never_disturbs_the_game(application, tmp_path: Path) -> None:
    window = make_window(BrokenStore(tmp_path))
    for _ in range(2):
        lose(window)
        window._history.wait(5000)
        QTest.qWait(20)
        window.reset_game()
    assert window._notifier.titles.count("历史记录") == 1
    win(window)
    window.open_history()
    wait_until(lambda: "读取历史记录失败" in window.history_window.status_text)
    window.close()


def test_battles_are_saved_through_the_main_window(window: MainWindow, store: HistoryStore) -> None:
    window.open_battle()
    battle = window.battle_window
    battle.start_battle()
    for _ in range(battle.COUNTDOWN_SECONDS):
        battle._advance_countdown()
    battle.surrender()
    window._history.wait(5000)
    (game,) = store.games(GameMode.BATTLE)
    assert game.winner is Side.AGENT
    replay = ReplayWindow(store.load(game.game_id))
    assert len(replay.replay.sides) == 2
