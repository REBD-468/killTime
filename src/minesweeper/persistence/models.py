"""Persistent application data models."""

from dataclasses import dataclass, field
from typing import Final

from minesweeper.core import BEGINNER, Difficulty

CLASSIC_THEME: Final = "classic"
DARK_THEME: Final = "dark"
VALID_THEMES: Final = frozenset({CLASSIC_THEME, DARK_THEME})


@dataclass(frozen=True, slots=True)
class AppSettings:
    """User preferences restored when the application starts."""

    difficulty: Difficulty = BEGINNER
    theme: str = CLASSIC_THEME
    sound_enabled: bool = True


@dataclass(frozen=True, slots=True)
class AppData:
    """Versioned settings and records stored by a repository."""

    settings: AppSettings = AppSettings()
    best_times: dict[str, int] = field(default_factory=dict)


def difficulty_key(difficulty: Difficulty) -> str:
    """Return a stable record key for classic and custom boards."""
    if difficulty.name in {"beginner", "intermediate", "expert"}:
        return difficulty.name
    return f"custom:{difficulty.rows}x{difficulty.columns}:{difficulty.mines}"
