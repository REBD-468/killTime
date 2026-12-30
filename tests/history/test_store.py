import json
import sqlite3
from contextlib import closing
from dataclasses import replace
from pathlib import Path

import pytest

from minesweeper.battle import RecordedAction, Side
from minesweeper.core import BEGINNER, EXPERT, Action, ActionType, GameStatus, Position
from minesweeper.history import (
    AgentInfo,
    GameMode,
    GameRecord,
    HistoryStore,
    SideRow,
    SideSummary,
    summarize,
)

V1_BATTLE = Path(__file__).with_name("battle_v1.json")


def make_record(
    minute: int = 0,
    *,
    mode: GameMode = GameMode.SOLO,
    won: bool = True,
    reason: str | None = None,
    guesses: tuple[bool | None, ...] = (None,),
) -> GameRecord:
    side = Side.AGENT if mode is GameMode.WATCH else Side.PLAYER
    status = GameStatus.WON if won else GameStatus.LOST
    actions = tuple(
        RecordedAction(
            side,
            Action(ActionType.REVEAL, Position(0, i)),
            float(i),
            status if i == len(guesses) - 1 else GameStatus.ACTIVE,
            guess,
        )
        for i, guess in enumerate(guesses)
    )
    return GameRecord(
        mode=mode,
        started_at=f"2026-12-30T10:{minute:02d}:00+00:00",
        difficulty=BEGINNER,
        seed=1,
        opening=None,
        agent=AgentInfo("困难") if mode is not GameMode.SOLO else None,
        actions=actions,
        winner=side if won else None,
        reason=reason or ("completed" if won else "exploded"),
        sides={side: SideSummary(10.0 + minute, 1.0 if won else 0.5, len(actions), status)},
    )


@pytest.fixture
def store(tmp_path: Path) -> HistoryStore:
    return HistoryStore(tmp_path)


def test_games_are_listed_newest_first_and_load_unchanged(store: HistoryStore) -> None:
    records = [make_record(2), make_record(0, mode=GameMode.WATCH), make_record(1, won=False)]
    for record in records:
        store.save(record)
    games = store.games()
    assert [game.started_at[14:16] for game in games] == ["02", "01", "00"]
    assert games[0].winner is Side.PLAYER and games[1].winner is None
    assert games[2].agent == "困难" and games[0].elapsed == 12.0
    assert store.load(games[0].game_id) == records[0]
    assert [game.mode for game in store.games(GameMode.WATCH)] == [GameMode.WATCH]
    assert store.games(GameMode.BATTLE) == []
    assert len(store.games(limit=2)) == 2
    with pytest.raises(KeyError):
        store.load(999)


def test_statistics_come_from_counted_games_of_the_chosen_mode(store: HistoryStore) -> None:
    store.save(make_record(0))
    store.save(make_record(1, won=False))
    store.save(make_record(2, mode=GameMode.WATCH, won=False, guesses=(False, True, False, True)))
    store.save(make_record(3, mode=GameMode.WATCH, reason="agent_failed"))
    everything = store.statistics()
    assert {row.actor for row in everything.actors} == {None, "困难"}
    agent = next(row for row in everything.actors if row.actor == "困难")
    assert (agent.games, agent.wins) == (1, 0)
    assert (agent.certain, agent.guesses, agent.guess_hits) == (2, 2, 1)
    assert agent.certain_rate == 0.5 and agent.guess_success_rate == 0.5
    solo = store.statistics(GameMode.SOLO)
    assert {row.actor for row in solo.actors} == {None}
    assert solo.actors[0].win_rate == 0.5
    assert store.statistics(GameMode.BATTLE).actors == ()


def test_summary_calculations_and_streaks() -> None:
    def row(won: bool, difficulty: str = "beginner", elapsed: float = 10.0) -> SideRow:
        return SideRow(None, difficulty, won, won, elapsed, 4, 0, 0, 0)

    result = summarize(
        [row(True), row(True, elapsed=20), row(False, elapsed=1), row(True, "expert", 90)]
    )
    assert (result.current_streak, result.best_streak) == (1, 2)
    assert [r.difficulty for r in result.actors] == [None, "beginner", "expert"]
    total, beginner, _ = result.actors
    assert total.games == 4 and total.win_rate == 0.75
    assert beginner.average_seconds == 15 and beginner.best_seconds == 10  # Losses do not count.
    assert beginner.certain_rate is None and beginner.guess_success_rate is None
    lost = summarize([row(False)])
    assert lost.actors[0].average_seconds is None and lost.current_streak == 0


def test_old_battle_logs_are_imported_once_and_kept(store: HistoryStore, tmp_path: Path) -> None:
    logs = tmp_path / "battles"
    logs.mkdir()
    (logs / "20261229-080000-abcd.json").write_bytes(V1_BATTLE.read_bytes())
    (logs / "20261229-080001-bad.json").write_text("{not json", encoding="utf-8")
    for _ in range(2):
        assert [game.mode for game in store.games()] == [GameMode.BATTLE]
    assert [game.mode for game in HistoryStore(tmp_path).games()] == [GameMode.BATTLE]
    assert len(list(logs.iterdir())) == 2
    actors = {row.actor: row for row in store.statistics().actors if row.difficulty is None}
    assert set(actors) == {None, "专家"}
    assert actors["专家"].certain_rate is None  # Version 1 did not say what was a guess.


def test_damaged_database_is_set_aside(store: HistoryStore, tmp_path: Path) -> None:
    (tmp_path / "history.db").write_bytes(b"this is not a database" * 100)
    store.save(make_record())
    assert len(store.games()) == 1
    (damaged,) = tmp_path.glob("history-damaged-*.db")
    assert damaged.read_bytes().startswith(b"this is not")


def test_records_wait_in_files_while_the_database_is_unusable(
    store: HistoryStore, tmp_path: Path
) -> None:
    store.save(make_record(0))
    with closing(sqlite3.connect(store.path)) as connection:
        connection.execute("PRAGMA user_version = 99")
    store.save(make_record(1))
    assert len(list((tmp_path / "pending").glob("*.json"))) == 1
    with pytest.raises(sqlite3.Error):
        store.games()

    with closing(sqlite3.connect(store.path)) as connection:
        connection.execute("PRAGMA user_version = 1")
    assert len(store.games()) == 2
    assert list((tmp_path / "pending").glob("*.json")) == []
    assert len(store.games()) == 2


def test_save_fails_only_when_the_fallback_fails_too(tmp_path: Path) -> None:
    blocked = tmp_path / "file"
    blocked.write_text("not a directory", encoding="utf-8")
    with pytest.raises(OSError):
        HistoryStore(blocked).save(make_record())


def test_difficulty_is_stored_by_its_key(store: HistoryStore) -> None:
    store.save(replace(make_record(), difficulty=EXPERT))
    assert store.games()[0].difficulty == "expert"
    with closing(sqlite3.connect(store.path)) as connection:
        raw = json.loads(connection.execute("SELECT record FROM games").fetchone()[0])
    assert raw["board"]["columns"] == 30
