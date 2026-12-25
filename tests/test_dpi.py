import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize("scale", ["1.0", "1.25", "1.5", "2.0"])
def test_classic_windows_fit_contents_at_common_scale_factors(tmp_path: Path, scale: str) -> None:
    script = """
from minesweeper.core import BEGINNER, INTERMEDIATE, EXPERT
from minesweeper.main import create_application
from minesweeper.ui.main_window import MainWindow
app = create_application([])
window = MainWindow()
for difficulty in (BEGINNER, INTERMEDIATE, EXPERT):
    window.select_difficulty(difficulty)
    window.show()
    app.processEvents()
    assert window.width() >= window.board.width()
    assert window.height() > window.board.height()
    assert window.centralWidget().rect().contains(window.board.geometry())
window.close()
"""
    environment = os.environ.copy()
    environment.update(
        {
            "QT_QPA_PLATFORM": "offscreen",
            "QT_SCALE_FACTOR": scale,
            "MINESWEEPER_DATA_DIR": str(tmp_path / scale),
        }
    )

    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=Path(__file__).parents[1],
        env=environment,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )

    assert result.returncode == 0, result.stderr
