import pytest
from cells import click
from PySide6.QtCore import QRect
from PySide6.QtGui import QScreen

from minesweeper.core import (
    BEGINNER,
    EXPERT,
    Difficulty,
    GameStatus,
    MinesweeperGame,
    Position,
)
from minesweeper.ui.battle_window import BattleWindow
from minesweeper.ui.main_window import MainWindow

LARGEST = Difficulty(24, 30, 150)


@pytest.fixture(params=[(1093, 574), (1280, 680), (1536, 824), (1920, 1040), (2560, 1400)])
def screen(request, monkeypatch) -> QRect:
    """Available desktop sizes of common laptops and monitors, after display scaling."""
    area = QRect(0, 0, *request.param)
    monkeypatch.setattr(QScreen, "availableGeometry", lambda self: area)
    return area


@pytest.mark.parametrize("difficulty", [BEGINNER, EXPERT, LARGEST])
def test_windows_fit_on_the_screen(application, screen: QRect, difficulty: Difficulty) -> None:
    battle = BattleWindow(difficulty)
    for window in (MainWindow(difficulty), battle):
        window.show()
        application.processEvents()
        assert window.width() <= screen.width()
        assert window.height() + 30 <= screen.height()
        window.close()
    player, agent = battle.player_panel.board, battle.agent_panel.board
    assert player.cell_size >= agent.cell_size >= 12


def test_larger_screens_get_larger_cells(application, monkeypatch) -> None:
    sizes = []
    for area in (QRect(0, 0, 1280, 680), QRect(0, 0, 2560, 1400)):
        monkeypatch.setattr(QScreen, "availableGeometry", lambda self, area=area: area)
        window = MainWindow(EXPERT)
        window.show()
        application.processEvents()
        sizes.append(window.board.cell_size)
        window.close()
    assert sizes[0] == 28 and sizes[1] == 40


def test_boards_follow_the_window_size(application) -> None:
    window = MainWindow(
        BEGINNER, game_factory=lambda difficulty: MinesweeperGame(difficulty, seed=1)
    )
    window.set_sound_enabled(False)
    window.show()
    window.resize(700, 760)
    application.processEvents()
    chosen = window.board.cell_size
    assert chosen > 60
    click(window.board, Position(4, 4))
    assert window.game.status is GameStatus.ACTIVE

    window.select_difficulty(Difficulty(9, 10, 10))  # The chosen scale is kept.
    application.processEvents()
    assert abs(window.board.cell_size - chosen) <= 1
    window.showMaximized()
    application.processEvents()
    size = window.size()
    window.select_difficulty(EXPERT)
    application.processEvents()
    assert window.isMaximized() and window.size() == size
    window.close()


def test_battle_boards_grow_with_the_window(application) -> None:
    window = BattleWindow(BEGINNER)
    window.show()
    before = window.player_panel.board.cell_size
    window.resize(1400, 1000)
    application.processEvents()
    assert window.player_panel.board.cell_size > before
    assert window.agent_panel.board.cell_size > before
    window.close()
