from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def isolated_application_data(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Keep every automated test away from the real Windows user profile."""
    monkeypatch.setenv("MINESWEEPER_DATA_DIR", str(tmp_path / "app-data"))
