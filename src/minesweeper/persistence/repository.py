"""JSON-backed application settings and best-time repository."""

import json
import os
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Final, Protocol, cast

from minesweeper.core import BEGINNER, EXPERT, INTERMEDIATE, Difficulty
from minesweeper.persistence.models import (
    CLASSIC_THEME,
    VALID_THEMES,
    AppData,
    AppSettings,
    difficulty_key,
)

SCHEMA_VERSION: Final = 1
DATA_DIRECTORY_ENV: Final = "MINESWEEPER_DATA_DIR"


class AppRepository(Protocol):
    """Storage boundary that can later be backed by SQLite."""

    def load(self) -> AppData: ...

    def save_settings(self, settings: AppSettings) -> None: ...

    def best_time(self, difficulty: Difficulty) -> int | None: ...

    def record_best_time(self, difficulty: Difficulty, seconds: int) -> bool: ...

    def all_best_times(self) -> Mapping[str, int]: ...


def application_data_directory() -> Path:
    """Return the per-user directory for application-owned data."""
    override = os.environ.get(DATA_DIRECTORY_ENV)
    if override:
        return Path(override).expanduser()
    local_app_data = os.environ.get("LOCALAPPDATA")
    base = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
    return base / "ClassicMinesweeper"


class JsonAppRepository:
    """Persist application data as validated, atomically replaced JSON."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or application_data_directory() / "settings.json"
        self._data = self._read()

    def load(self) -> AppData:
        return AppData(self._data.settings, dict(self._data.best_times))

    def save_settings(self, settings: AppSettings) -> None:
        self._data = AppData(settings, dict(self._data.best_times))
        self._write()

    def best_time(self, difficulty: Difficulty) -> int | None:
        return self._data.best_times.get(difficulty_key(difficulty))

    def record_best_time(self, difficulty: Difficulty, seconds: int) -> bool:
        if seconds <= 0:
            return False
        key = difficulty_key(difficulty)
        previous = self._data.best_times.get(key)
        if previous is not None and previous <= seconds:
            return False
        best_times = dict(self._data.best_times)
        best_times[key] = seconds
        self._data = AppData(self._data.settings, best_times)
        self._write()
        return True

    def all_best_times(self) -> Mapping[str, int]:
        return dict(self._data.best_times)

    def _read(self) -> AppData:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            return AppData()
        if not isinstance(raw, dict):
            return AppData()
        migrated = self._migrate(cast(dict[str, Any], raw))
        if migrated is None:
            return AppData()
        return self._decode(migrated)

    @staticmethod
    def _migrate(raw: dict[str, Any]) -> dict[str, Any] | None:
        """Return current-schema data; future versions can add migration steps here."""
        version = raw.get("schema_version")
        if version == SCHEMA_VERSION:
            return raw
        return None

    @staticmethod
    def _decode(raw: dict[str, Any]) -> AppData:
        settings_raw = raw.get("settings")
        settings = AppSettings()
        if isinstance(settings_raw, dict):
            settings = AppSettings(
                difficulty=JsonAppRepository._decode_difficulty(settings_raw.get("difficulty")),
                theme=JsonAppRepository._decode_theme(settings_raw.get("theme")),
                sound_enabled=JsonAppRepository._decode_sound(settings_raw.get("sound_enabled")),
            )

        best_times: dict[str, int] = {}
        records_raw = raw.get("best_times")
        if isinstance(records_raw, dict):
            for key, value in records_raw.items():
                if (
                    isinstance(key, str)
                    and isinstance(value, int)
                    and not isinstance(value, bool)
                    and 0 < value <= 999
                ):
                    best_times[key] = value
        return AppData(settings, best_times)

    @staticmethod
    def _decode_difficulty(raw: object) -> Difficulty:
        if not isinstance(raw, dict):
            return BEGINNER
        try:
            rows = raw["rows"]
            columns = raw["columns"]
            mines = raw["mines"]
            name = raw["name"]
            if any(isinstance(value, bool) for value in (rows, columns, mines)):
                return BEGINNER
            if not all(isinstance(value, int) for value in (rows, columns, mines)):
                return BEGINNER
            if not isinstance(name, str):
                return BEGINNER
            difficulty = Difficulty(rows=rows, columns=columns, mines=mines, name=name)
        except (KeyError, ValueError):
            return BEGINNER

        classic = {item.name: item for item in (BEGINNER, INTERMEDIATE, EXPERT)}
        if difficulty.name in classic:
            return classic[difficulty.name] if difficulty == classic[difficulty.name] else BEGINNER
        if difficulty.name != "custom":
            return BEGINNER
        maximum_mines = min(668, difficulty.rows * difficulty.columns - 1)
        if not (
            9 <= difficulty.rows <= 24
            and 9 <= difficulty.columns <= 30
            and 10 <= difficulty.mines <= maximum_mines
        ):
            return BEGINNER
        return difficulty

    @staticmethod
    def _decode_theme(raw: object) -> str:
        return raw if isinstance(raw, str) and raw in VALID_THEMES else CLASSIC_THEME

    @staticmethod
    def _decode_sound(raw: object) -> bool:
        return raw if isinstance(raw, bool) else True

    def _write(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = self._encode(self._data)
        file_descriptor, temporary_name = tempfile.mkstemp(
            dir=self.path.parent,
            prefix=f".{self.path.name}.",
            suffix=".tmp",
        )
        temporary_path = Path(temporary_name)
        try:
            with os.fdopen(file_descriptor, "w", encoding="utf-8", newline="\n") as stream:
                json.dump(payload, stream, ensure_ascii=False, indent=2, sort_keys=True)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary_path, self.path)
        except BaseException:
            temporary_path.unlink(missing_ok=True)
            raise

    @staticmethod
    def _encode(data: AppData) -> dict[str, object]:
        difficulty = data.settings.difficulty
        return {
            "schema_version": SCHEMA_VERSION,
            "settings": {
                "difficulty": {
                    "rows": difficulty.rows,
                    "columns": difficulty.columns,
                    "mines": difficulty.mines,
                    "name": difficulty.name,
                },
                "theme": data.settings.theme,
                "sound_enabled": data.settings.sound_enabled,
            },
            "best_times": dict(data.best_times),
        }
