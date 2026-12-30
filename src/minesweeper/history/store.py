"""SQLite storage of finished games."""

import json
import logging
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from time import time_ns
from typing import Final
from uuid import uuid4

from minesweeper.battle import BattleReason, Side
from minesweeper.core import GameStatus
from minesweeper.history.record import GameMode, GameRecord
from minesweeper.history.statistics import HistoryStatistics, SideRow, summarize
from minesweeper.persistence import BattleLogStore, application_data_directory, difficulty_key

logger = logging.getLogger(__name__)

DATABASE_VERSION: Final = 1

_SCHEMA = """
CREATE TABLE games (
    id INTEGER PRIMARY KEY,
    uid TEXT NOT NULL UNIQUE,
    started_at TEXT NOT NULL,
    mode TEXT NOT NULL,
    difficulty TEXT NOT NULL,
    agent TEXT,
    winner TEXT,
    reason TEXT NOT NULL,
    counts INTEGER NOT NULL,
    record TEXT NOT NULL
);
CREATE INDEX games_by_start ON games (started_at);
CREATE TABLE sides (
    game_id INTEGER NOT NULL REFERENCES games (id),
    side TEXT NOT NULL,
    actor TEXT,
    won INTEGER NOT NULL,
    completed INTEGER NOT NULL,
    elapsed REAL NOT NULL,
    actions INTEGER NOT NULL,
    certain INTEGER NOT NULL,
    guesses INTEGER NOT NULL,
    guess_hits INTEGER NOT NULL,
    PRIMARY KEY (game_id, side)
);
"""


@dataclass(frozen=True, slots=True)
class GameSummary:
    """One line of the history list."""

    game_id: int
    started_at: str
    mode: GameMode
    difficulty: str
    agent: str | None
    winner: Side | None
    reason: str
    elapsed: float
    actions: int


class HistoryStore:
    """Save, list, and analyze games. Every call opens its own connection.

    A record the database cannot take is kept as a JSON file and imported later, like the
    battle logs written before the database existed.
    """

    def __init__(self, directory: Path | None = None) -> None:
        root = directory or application_data_directory()
        self.path = root / "history.db"
        self._battle_logs = BattleLogStore(root / "battles")
        self._pending = BattleLogStore(root / "pending")
        self._unreadable: set[Path] = set()

    def save(self, record: GameRecord) -> None:
        """Store a record, falling back to a file; raise ``OSError`` only if both fail."""
        try:
            with self._connection() as connection:
                _insert(connection, uuid4().hex, record)
        except (sqlite3.Error, OSError):
            logger.exception("Could not write to the history database; keeping a file instead")
            self._pending.save(record.to_json())

    def games(self, mode: GameMode | None = None, *, limit: int = 500) -> list[GameSummary]:
        """Return the newest games first."""
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT id, started_at, mode, difficulty, agent, winner, reason,
                       (SELECT MAX(elapsed) FROM sides WHERE game_id = id),
                       (SELECT SUM(actions) FROM sides WHERE game_id = id)
                FROM games WHERE ? IS NULL OR mode = ?
                ORDER BY started_at DESC, id DESC LIMIT ?
                """,
                (*_filter(mode), limit),
            ).fetchall()
        return [
            GameSummary(
                row[0],
                row[1],
                GameMode(row[2]),
                row[3],
                row[4],
                None if row[5] is None else Side(row[5]),
                *row[6:],
            )
            for row in rows
        ]

    def load(self, game_id: int) -> GameRecord:
        with self._connection() as connection:
            row = connection.execute("SELECT record FROM games WHERE id = ?", (game_id,)).fetchone()
        if row is None:
            raise KeyError(game_id)
        return GameRecord.from_json(json.loads(row[0]))

    def statistics(self, mode: GameMode | None = None) -> HistoryStatistics:
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT actor, difficulty, won, completed, elapsed, actions,
                       certain, guesses, guess_hits
                FROM sides JOIN games ON id = game_id
                WHERE counts AND (? IS NULL OR mode = ?)
                ORDER BY started_at, id
                """,
                _filter(mode),
            ).fetchall()
        return summarize(SideRow(r[0], r[1], bool(r[2]), bool(r[3]), *r[4:]) for r in rows)

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        try:
            connection = self._open()
        except sqlite3.DatabaseError as error:
            # Errors raised by Python code carry no SQLite error code.
            code = getattr(error, "sqlite_errorcode", None)
            if code not in {sqlite3.SQLITE_NOTADB, sqlite3.SQLITE_CORRUPT}:
                raise
            damaged = self.path.with_name(f"history-damaged-{time_ns()}.db")
            logger.error("The history database is damaged; moving it to %s", damaged)
            self.path.replace(damaged)
            connection = self._open()
        with closing(connection), connection:
            yield connection

    def _open(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path, timeout=5)
        try:
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version > DATABASE_VERSION:
                raise sqlite3.NotSupportedError("history database is from a newer game version")
            if version == 0:
                connection.executescript(
                    f"BEGIN IMMEDIATE; {_SCHEMA} PRAGMA user_version = {DATABASE_VERSION}; COMMIT;"
                )
            self._import_files(connection)
        except BaseException:
            connection.close()
            raise
        return connection

    def _import_files(self, connection: sqlite3.Connection) -> None:
        """Take in record files once each; only our own pending files are then removed."""
        for source, files in (("battles", self._battle_logs), ("pending", self._pending)):
            for path in files.paths():
                uid = f"{source}/{path.name}"
                if path in self._unreadable:
                    continue
                known = connection.execute("SELECT 1 FROM games WHERE uid = ?", (uid,)).fetchone()
                if known is None:
                    try:
                        record = GameRecord.from_json(json.loads(path.read_text(encoding="utf-8")))
                    except (OSError, ValueError) as error:
                        logger.warning("Skipping unreadable game record %s: %s", path, error)
                        self._unreadable.add(path)
                        continue
                    with connection:
                        _insert(connection, uid, record)
                if files is self._pending:
                    path.unlink(missing_ok=True)


def _filter(mode: GameMode | None) -> tuple[str | None, str | None]:
    value = None if mode is None else mode.value
    return value, value


def _insert(connection: sqlite3.Connection, uid: str, record: GameRecord) -> None:
    game_id = connection.execute(
        """
        INSERT INTO games (uid, started_at, mode, difficulty, agent, winner, reason, counts, record)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            uid,
            record.started_at,
            record.mode.value,
            difficulty_key(record.difficulty),
            None if record.agent is None else record.agent.name,
            None if record.winner is None else record.winner.value,
            record.reason,
            record.reason != BattleReason.AGENT_FAILED.value,
            json.dumps(record.to_json(), ensure_ascii=False, separators=(",", ":")),
        ),
    ).lastrowid
    for side, summary in record.sides.items():
        entries = [entry for entry in record.actions if entry.side is side]
        guesses = [entry for entry in entries if entry.guess]
        connection.execute(
            "INSERT INTO sides VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                game_id,
                side.value,
                record.agent.name if side is Side.AGENT and record.agent is not None else None,
                record.winner is side,
                summary.status is GameStatus.WON,
                summary.elapsed,
                summary.actions,
                sum(entry.guess is False for entry in entries),
                len(guesses),
                sum(entry.status_after is not GameStatus.LOST for entry in guesses),
            ),
        )
