"""Run history storage on a worker thread and report back to the main thread."""

import logging
from collections.abc import Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, SignalInstance

from minesweeper.history import GameMode, GameRecord, HistoryStore

logger = logging.getLogger(__name__)


class _Task(QRunnable):
    def __init__(self, work: Callable[[], None]) -> None:
        super().__init__()
        self._work = work

    def run(self) -> None:
        self._work()


class HistoryService(QObject):
    """Queue storage work so that slow or broken storage never blocks or ends a game.

    One thread runs everything in order, so a query sees the games saved before it.
    """

    saved = Signal()
    save_failed = Signal(str)
    overview_ready = Signal(object, object, object)  # mode, list[GameSummary], HistoryStatistics
    record_ready = Signal(int, object)  # game id, GameRecord
    query_failed = Signal(str)

    def __init__(self, store: HistoryStore | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._store = store or HistoryStore()
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)

    def save(self, record: GameRecord) -> None:
        def work() -> None:
            self._store.save(record)
            self.saved.emit()

        self._run(work, self.save_failed, "对局记录保存失败")

    def request_overview(self, mode: GameMode | None) -> None:
        """Load the game list and statistics for one mode, or all modes."""

        def work() -> None:
            self.overview_ready.emit(mode, self._store.games(mode), self._store.statistics(mode))

        self._run(work, self.query_failed, "读取历史记录失败")

    def request_record(self, game_id: int) -> None:
        def work() -> None:
            self.record_ready.emit(game_id, self._store.load(game_id))

        self._run(work, self.query_failed, "读取对局失败")

    def wait(self, timeout_ms: int) -> bool:
        """Wait for queued work, for example to finish saving before the application exits."""
        return self._pool.waitForDone(timeout_ms)

    def _run(self, work: Callable[[], None], failed: SignalInstance, message: str) -> None:
        def guarded() -> None:
            try:
                work()
            except Exception as error:
                logger.exception("History operation failed")
                failed.emit(f"{message}:{error}")

        self._pool.start(_Task(guarded))
