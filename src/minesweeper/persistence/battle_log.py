"""One JSON file per finished battle."""

from collections.abc import Mapping
from pathlib import Path
from uuid import uuid4

from minesweeper import __version__
from minesweeper.persistence.atomic import write_json_atomically
from minesweeper.persistence.repository import application_data_directory

BATTLE_LOG_SCHEMA_VERSION = 1


class BattleLogStore:
    """Append-only directory of battle records."""

    def __init__(self, directory: Path | None = None) -> None:
        self.directory = directory or application_data_directory() / "battles"

    def save(self, record: Mapping[str, object]) -> Path:
        """Write a record under a unique name that sorts by start time."""
        stamp = str(record["started_at"])[:19].replace("-", "").replace(":", "").replace("T", "-")
        path = self.directory / f"{stamp}-{uuid4().hex[:8]}.json"
        header = {"schema_version": BATTLE_LOG_SCHEMA_VERSION, "game_version": __version__}
        write_json_atomically(path, header | dict(record))
        return path
