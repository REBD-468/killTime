from collections.abc import Mapping
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QSpinBox

from minesweeper.core import Difficulty, GameStatus, MinesweeperGame, Position
from minesweeper.persistence import DARK_THEME, AppSettings, JsonAppRepository
from minesweeper.ui.custom_difficulty_dialog import CustomDifficultyDialog
from minesweeper.ui.main_window import MainWindow


class RecordingSoundPlayer:
    def __init__(self) -> None:
        self.events: list[str] = []

    def play(self, event: str) -> None:
        self.events.append(event)


class RecordingNotifier:
    def __init__(self) -> None:
        self.results: list[tuple[str, str]] = []
        self.records: Mapping[str, int] = {}

    def show_result(self, parent, title: str, message: str) -> None:
        self.results.append((title, message))

    def show_records(self, parent, records: Mapping[str, int]) -> None:
        self.records = dict(records)


class AcceptedCustomDialog:
    def __init__(self, difficulty: Difficulty, parent) -> None:
        self.difficulty = Difficulty(12, 18, 35)

    def exec(self) -> QDialog.DialogCode:
        return QDialog.DialogCode.Accepted


def make_repository(tmp_path: Path, settings: AppSettings | None = None) -> JsonAppRepository:
    repository = JsonAppRepository(tmp_path / "settings.json")
    repository.save_settings(settings or AppSettings())
    return repository


def test_custom_dialog_enforces_supported_bounds_and_dynamic_mine_limit(application) -> None:
    dialog = CustomDifficultyDialog(Difficulty(24, 30, 668))

    assert dialog.difficulty == Difficulty(24, 30, 668)
    assert dialog.maximum_mines == 668

    rows = dialog.findChild(QSpinBox, "rowsSpinBox")
    columns = dialog.findChild(QSpinBox, "columnsSpinBox")
    assert rows is not None and columns is not None
    rows.setValue(9)
    columns.setValue(9)

    assert dialog.maximum_mines == 80
    assert dialog.difficulty.mines == 80


def test_custom_selection_rebuilds_and_persists_board(application, tmp_path: Path) -> None:
    repository = make_repository(tmp_path)
    window = MainWindow(repository=repository, dialog_factory=AcceptedCustomDialog)

    window.choose_custom_difficulty()

    assert window.difficulty == Difficulty(12, 18, 35)
    assert (window.board.rows, window.board.columns) == (12, 18)
    assert JsonAppRepository(repository.path).load().settings.difficulty == window.difficulty


def test_window_restores_recent_difficulty_theme_and_sound(application, tmp_path: Path) -> None:
    settings = AppSettings(Difficulty(10, 14, 22), DARK_THEME, False)
    repository = make_repository(tmp_path, settings)

    window = MainWindow(repository=repository)

    assert window.difficulty == settings.difficulty
    assert window.theme_name == DARK_THEME
    assert not window.sound_enabled


def test_pause_hides_board_stops_time_and_blocks_actions(application, tmp_path: Path) -> None:
    window = MainWindow(
        Difficulty(2, 2, 1),
        game_factory=lambda difficulty: MinesweeperGame(difficulty, seed=4),
        repository=make_repository(tmp_path),
        notifier=RecordingNotifier(),
    )
    window.show()
    QTest.mouseClick(window.board.button_at(Position(0, 0)), Qt.MouseButton.LeftButton)
    assert window.game.status is GameStatus.ACTIVE

    window.toggle_pause()
    state_before = window.game.public_state()
    window._tick_timer()
    window._reveal(Position(0, 1))

    assert window.paused
    assert not window.timer_active
    assert not window.board.isVisible()
    assert window.elapsed_seconds == 0
    assert window.game.public_state() == state_before

    QTest.keyClick(window, Qt.Key.Key_P)
    assert not window.paused
    assert window.timer_active
    assert window.board.isVisible()


def test_theme_and_sound_setting_persist_and_audio_respects_toggle(
    application, tmp_path: Path
) -> None:
    repository = make_repository(tmp_path)
    sound = RecordingSoundPlayer()
    window = MainWindow(repository=repository, sound_player=sound, notifier=RecordingNotifier())

    window.select_theme(DARK_THEME)
    window._toggle_flag(Position(0, 0))
    window.set_sound_enabled(False)
    window._toggle_flag(Position(0, 0))

    assert window.theme_name == DARK_THEME
    assert sound.events == ["flag"]
    restored = JsonAppRepository(repository.path).load().settings
    assert restored.theme == DARK_THEME
    assert not restored.sound_enabled


def test_win_records_best_time_notifies_plays_sound_and_animates(
    application, tmp_path: Path
) -> None:
    repository = make_repository(tmp_path)
    sound = RecordingSoundPlayer()
    notifier = RecordingNotifier()
    window = MainWindow(
        Difficulty(1, 2, 1),
        repository=repository,
        sound_player=sound,
        notifier=notifier,
    )
    window._elapsed_seconds = 7

    window._reveal(Position(0, 0))

    assert window.game.status is GameStatus.WON
    assert repository.best_time(window.difficulty) == 7
    assert sound.events == ["reveal", "win"]
    assert notifier.results == [("胜利", "完成用时:7 秒\n刷新了最佳成绩!")]
    assert window.animation_active

    for _ in range(6):
        window._advance_win_animation()
    assert not window.animation_active


def test_loss_notifies_and_does_not_record_time(application, tmp_path: Path) -> None:
    repository = make_repository(tmp_path)
    sound = RecordingSoundPlayer()
    notifier = RecordingNotifier()
    window = MainWindow(
        Difficulty(2, 2, 1),
        repository=repository,
        sound_player=sound,
        notifier=notifier,
    )
    window._reveal(Position(0, 0))
    mine = next(iter(window.game._mine_positions))

    window._reveal(mine)

    assert window.game.status is GameStatus.LOST
    assert repository.best_time(window.difficulty) is None
    assert sound.events[-2:] == ["reveal", "loss"]
    assert notifier.results == [("游戏结束", "很遗憾,你踩到地雷了。")]
