import ast
from pathlib import Path

from minesweeper.core import Difficulty, GameStatus, MinesweeperGame

CORE_DIRECTORY = Path(__file__).parents[2] / "src" / "minesweeper" / "core"


def test_core_does_not_import_pyside() -> None:
    offenders: list[str] = []
    for path in CORE_DIRECTORY.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            else:
                continue
            if any(name.startswith("PySide6") for name in names):
                offenders.append(path.name)

    assert offenders == []


def test_public_properties_do_not_allow_direct_state_replacement() -> None:
    game = MinesweeperGame(Difficulty(3, 3, 1), seed=1)

    assert game.status is GameStatus.READY
    assert not hasattr(type(game).status, "fset") or type(game).status.fset is None
    assert not hasattr(type(game).flag_count, "fset") or type(game).flag_count.fset is None
