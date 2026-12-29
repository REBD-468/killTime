import json
from pathlib import Path

import pytest
from PySide6.QtCore import QElapsedTimer, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QComboBox, QPushButton

from minesweeper.battle import BattlePhase, Side
from minesweeper.core import BEGINNER, EXPERT, CellState, Difficulty, GameStatus, Position
from minesweeper.persistence import BattleLogStore, JsonAppRepository
from minesweeper.ui.agent_controller import AgentRunState, InlineExecutor
from minesweeper.ui.battle_window import BattleWindow
from minesweeper.ui.main_window import MainWindow
from minesweeper.ui.themes import DARK


@pytest.fixture
def window(application, tmp_path: Path) -> BattleWindow:
    window = BattleWindow(
        BEGINNER,
        log_store=BattleLogStore(tmp_path / "battles"),
        executor=InlineExecutor(),
        seed_factory=lambda: 1,
    )
    window.show()
    yield window
    window.close()


def begin(window: BattleWindow) -> None:
    window.start_battle()
    for _ in range(window.COUNTDOWN_SECONDS):
        window._advance_countdown()


def finish(window: BattleWindow) -> None:
    game = window.match._games[Side.PLAYER]
    for row in game.public_state().cells:
        for cell in row:
            if cell.state is CellState.HIDDEN and cell.position not in game._mine_positions:
                window._reveal(cell.position)


def wait_until(condition, timeout_ms: int = 5000) -> None:
    clock = QElapsedTimer()
    clock.start()
    while not condition():
        assert clock.elapsed() < timeout_ms, "condition was not met in time"
        QTest.qWait(5)


def logs(tmp_path: Path) -> list[dict]:
    return [json.loads(p.read_text("utf-8")) for p in (tmp_path / "battles").glob("*.json")]


def test_countdown_locks_settings_and_blocks_play(window: BattleWindow) -> None:
    QTest.mouseClick(window.findChild(QPushButton, "battleStart"), Qt.MouseButton.LeftButton)
    assert window.status_text == "准备 3"
    assert all(not box.isEnabled() for box in window.findChildren(QComboBox))
    assert not window.findChild(QPushButton, "battleSurrender").isEnabled()
    match = window.match
    window.start_battle()
    window._reveal(Position(0, 0))
    window.toggle_pause()
    assert window.match is match
    assert match.phase is BattlePhase.READY
    assert match.public_state(Side.PLAYER).status is GameStatus.READY

    window._advance_countdown()
    assert window.status_text == "准备 2"
    window._advance_countdown()
    window._advance_countdown()
    assert match.phase is BattlePhase.RUNNING
    assert window.controller.state is AgentRunState.RUNNING
    assert window.controller.action_count == 0


def test_agent_board_is_hidden_until_the_battle_ends(window: BattleWindow, tmp_path: Path) -> None:
    begin(window)
    assert window.agent_panel.covered and not window.player_panel.covered
    window.surrender()
    assert not window.agent_panel.covered
    assert window.status_text == "AI 获胜:你放弃了本局"
    assert window.score_text == "比分  你 0 : 1 AI  平局 0"
    assert logs(tmp_path)[0]["result"]["reason"] == "surrendered"


def test_player_wins_by_finishing_first(window: BattleWindow, tmp_path: Path) -> None:
    begin(window)
    finish(window)
    wait_until(lambda: window.match.phase is BattlePhase.FINISHED)
    wait_until(lambda: window.status_text.startswith("你赢了"))
    assert window.score_text == "比分  你 1 : 0 AI  平局 0"
    assert window.player_panel.progress_value == 100
    assert window.controller.state is AgentRunState.IDLE
    record = logs(tmp_path)[0]
    assert record["result"]["winner"] == "player"
    assert record["board"]["seed"] == 1


def test_player_mine_ends_the_battle(window: BattleWindow) -> None:
    begin(window)
    mine = min(window.match._games[Side.PLAYER]._mine_positions)
    QTest.mouseClick(window.player_panel.board.button_at(mine), Qt.MouseButton.LeftButton)
    assert window.status_text == "AI 获胜:你踩到地雷"
    assert window.player_panel.board.button_at(mine).property("cellState") == "exploded"
    window._refresh()
    assert window.score_text == "比分  你 0 : 1 AI  平局 0"


def test_pause_hides_both_boards_and_stops_the_agent(window: BattleWindow) -> None:
    begin(window)
    QTest.keyClick(window, Qt.Key.Key_P)
    assert window.match.phase is BattlePhase.PAUSED
    assert window.player_panel.covered and window.agent_panel.covered
    assert window.controller.state is AgentRunState.PAUSED
    stats = window.player_panel.stats_text
    QTest.qWait(150)
    window._refresh()
    assert window.player_panel.stats_text == stats

    window.toggle_pause()
    assert window.match.phase is BattlePhase.RUNNING
    assert not window.player_panel.covered and window.agent_panel.covered
    assert window.controller.state is AgentRunState.RUNNING


def test_agent_respects_its_speed_limit_even_across_pauses(window: BattleWindow) -> None:
    window.findChild(QComboBox, "battleSpeed").setCurrentText("5 步/秒")
    begin(window)
    for _ in range(4):
        QTest.qWait(60)
        window.toggle_pause()
        window.toggle_pause()
    assert window.controller.action_count == 0
    wait_until(lambda: window.controller.action_count == 1)
    times = [e.elapsed for e in window.match.actions if e.side is Side.AGENT]
    assert times[0] >= 0.35


def test_full_battle_against_an_idle_player_and_rematch(
    window: BattleWindow, tmp_path: Path
) -> None:
    window.findChild(QComboBox, "battleLevel").setCurrentText("专家")
    begin(window)
    window.controller.set_interval(0)
    window.controller.pause()
    window.controller.start()
    wait_until(lambda: window.match.phase is BattlePhase.FINISHED)
    wait_until(lambda: len(logs(tmp_path)) == 1)
    record = logs(tmp_path)[0]
    assert record["agent"]["name"] == "专家"
    assert all(entry["side"] == "agent" for entry in record["actions"])
    assert window.findChild(QPushButton, "battleStart").text() == "再来一局"
    assert window.findChild(QComboBox, "battleLevel").isEnabled()

    first = window.match
    begin(window)
    assert window.match is not first and window.match.phase is BattlePhase.RUNNING
    assert window.agent_panel.covered
    assert window.controller.interval_ms == 1000


def test_agent_failure_voids_the_battle(window: BattleWindow, monkeypatch) -> None:
    begin(window)
    window.controller._fail("AI 运行出错")
    assert window.status_text == "AI 出错,本局不计分"
    assert window.score_text == "比分  你 0 : 0 AI  平局 0"


def test_log_failure_is_reported_without_losing_the_result(
    window: BattleWindow, monkeypatch
) -> None:
    def fail(record):
        raise OSError("disk full")

    monkeypatch.setattr(window._log_store, "save", fail)
    begin(window)
    window.surrender()
    assert "日志保存失败" in window.status_text
    assert window.score_text == "比分  你 0 : 1 AI  平局 0"


def test_settings_change_previews_a_new_board(window: BattleWindow) -> None:
    begin(window)
    window.surrender()
    window.findChild(QComboBox, "battleDifficulty").setCurrentText("高级")
    assert window.match is None
    assert (window.player_panel.board.rows, window.player_panel.board.columns) == (16, 30)
    assert window.agent_panel.board.cell_size <= window.player_panel.board.cell_size
    window.set_theme(DARK)
    begin(window)
    assert window.match.config.difficulty == EXPERT


def test_closing_abandons_the_battle(window: BattleWindow, tmp_path: Path) -> None:
    begin(window)
    window.close()
    assert window.match is None
    assert window.controller.state is AgentRunState.IDLE
    assert logs(tmp_path) == []


def test_main_window_opens_battles_and_pauses_its_own_game(application, tmp_path: Path) -> None:
    main = MainWindow(
        Difficulty(12, 18, 35), repository=JsonAppRepository(tmp_path / "settings.json")
    )
    main.set_sound_enabled(False)
    main.show()
    main._reveal(Position(5, 5))
    main.open_battle()
    battle = main.battle_window
    assert main.paused and battle.isVisible()
    assert battle.findChild(QComboBox, "battleDifficulty").currentData() == main.difficulty
    main.open_battle()
    assert main.battle_window is battle and main.paused
    main.close()
    assert not battle.isVisible()
