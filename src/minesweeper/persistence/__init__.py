"""Public persistence API for preferences and records."""

from minesweeper.persistence.models import (
    CLASSIC_THEME,
    DARK_THEME,
    AppData,
    AppSettings,
    difficulty_key,
)
from minesweeper.persistence.repository import (
    AppRepository,
    JsonAppRepository,
    application_data_directory,
)

__all__ = [
    "CLASSIC_THEME",
    "DARK_THEME",
    "AppData",
    "AppRepository",
    "AppSettings",
    "JsonAppRepository",
    "application_data_directory",
    "difficulty_key",
]
