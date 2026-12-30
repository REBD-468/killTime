"""Game records kept as one JSON file each.

Used for battles logged before the history database existed, and for records that the database
could not take.
"""

from collections.abc import Mapping
from pathlib import Path
from uuid import uuid4

from minesweeper.persistence.atomic import write_json_atomically


class BattleLogStore:
    """Directory of game record files."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory

    def save(self, record: Mapping[str, object]) -> Path:
        """Write a record under a unique name that sorts by start time."""
        stamp = str(record["started_at"])[:19].replace("-", "").replace(":", "").replace("T", "-")
        path = self.directory / f"{stamp}-{uuid4().hex[:8]}.json"
        write_json_atomically(path, record)
        return path

    def paths(self) -> list[Path]:
        """List the stored files in start order."""
        return sorted(self.directory.glob("*.json"))
