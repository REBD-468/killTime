"""Aggregate stored games into per-player statistics."""

from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SideRow:
    """One side of one counted game. ``actor`` is ``None`` for the human player."""

    actor: str | None
    difficulty: str
    won: bool
    completed: bool
    elapsed: float
    actions: int
    certain: int
    guesses: int
    guess_hits: int


@dataclass(frozen=True, slots=True)
class ActorStatistics:
    """``None`` marks an average without data. ``difficulty`` is ``None`` for the total."""

    actor: str | None
    difficulty: str | None
    games: int
    wins: int
    average_seconds: float | None
    best_seconds: float | None
    average_actions: float
    certain: int
    guesses: int
    guess_hits: int

    @property
    def win_rate(self) -> float:
        return self.wins / self.games

    @property
    def certain_rate(self) -> float | None:
        """Share of classified actions that were proven rather than guessed."""
        classified = self.certain + self.guesses
        return self.certain / classified if classified else None

    @property
    def guess_success_rate(self) -> float | None:
        return self.guess_hits / self.guesses if self.guesses else None


@dataclass(frozen=True, slots=True)
class HistoryStatistics:
    actors: tuple[ActorStatistics, ...]
    current_streak: int
    best_streak: int


def summarize(rows: Iterable[SideRow]) -> HistoryStatistics:
    """Aggregate rows given in the order the games were played."""
    groups: dict[tuple[str | None, str | None], list[SideRow]] = {}
    streak = best_streak = 0
    for row in rows:
        groups.setdefault((row.actor, None), []).append(row)
        groups.setdefault((row.actor, row.difficulty), []).append(row)
        if row.actor is None:
            streak = streak + 1 if row.won else 0
            best_streak = max(best_streak, streak)

    actors = [
        _aggregate(actor, difficulty, members) for (actor, difficulty), members in groups.items()
    ]
    # The player first, then agents by name; each total before its difficulties.
    order = {None: 0, "beginner": 1, "intermediate": 2, "expert": 3}
    actors.sort(
        key=lambda s: (
            s.actor is not None,
            s.actor or "",
            order.get(s.difficulty, 4),
            s.difficulty or "",
        )
    )
    return HistoryStatistics(tuple(actors), streak, best_streak)


def _aggregate(actor: str | None, difficulty: str | None, rows: list[SideRow]) -> ActorStatistics:
    times = [row.elapsed for row in rows if row.completed]
    return ActorStatistics(
        actor=actor,
        difficulty=difficulty,
        games=len(rows),
        wins=sum(row.won for row in rows),
        average_seconds=sum(times) / len(times) if times else None,
        best_seconds=min(times, default=None),
        average_actions=sum(row.actions for row in rows) / len(rows),
        certain=sum(row.certain for row in rows),
        guesses=sum(row.guesses for row in rows),
        guess_hits=sum(row.guess_hits for row in rows),
    )
