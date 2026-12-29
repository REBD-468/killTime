import ast
from dataclasses import FrozenInstanceError, fields
from pathlib import Path
from time import sleep

import pytest

from minesweeper.ai import (
    Action,
    ActionType,
    CancellationToken,
    GameInfo,
    RandomAgent,
    validate_action,
)
from minesweeper.core import (
    BEGINNER,
    CellState,
    Difficulty,
    GameStatus,
    MinesweeperGame,
    Position,
)

AI_DIRECTORY = Path(__file__).parents[2] / "src" / "minesweeper" / "ai"


def test_ai_package_does_not_import_qt_or_the_answer_board() -> None:
    for path in AI_DIRECTORY.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or "", *(alias.name for alias in node.names)]
            else:
                continue
            assert not any(name.startswith("PySide6") for name in names), path.name
            assert not {"MinesweeperGame", "Cell", "minesweeper.core.game"} & set(names), path.name


def test_agent_inputs_expose_no_seed_or_mines_during_play() -> None:
    game = MinesweeperGame(BEGINNER, seed=3)
    game.apply_action(Action(ActionType.REVEAL, Position(4, 4)))
    state = game.public_state()

    assert state.status is GameStatus.ACTIVE
    assert {field.name for field in fields(GameInfo)} == {"rows", "columns", "mine_count"}
    assert not any("seed" in field.name for field in fields(state))
    for row in state.cells:
        for cell in row:
            assert cell.terminal_has_mine is None
            if cell.state is not CellState.REVEALED:
                assert cell.adjacent_mines is None


def test_action_is_immutable() -> None:
    action = Action(ActionType.REVEAL, Position(0, 0))
    with pytest.raises(FrozenInstanceError):
        action.position = Position(1, 1)  # type: ignore[misc]


@pytest.mark.parametrize("seed", range(20))
def test_random_agent_always_reaches_a_terminal_state(seed: int) -> None:
    game = MinesweeperGame(BEGINNER, seed=seed)
    agent = RandomAgent(seed)
    for _ in range(BEGINNER.rows * BEGINNER.columns):
        decision = agent.choose_action(game.public_state(), CancellationToken())
        assert decision.action is not None
        assert validate_action(game.public_state(), decision.action) is None
        assert game.apply_action(decision.action).accepted
        if game.status in {GameStatus.WON, GameStatus.LOST}:
            return
    pytest.fail("random agent did not finish")


def test_random_agent_is_reproducible_and_gives_up_without_hidden_cells() -> None:
    game = MinesweeperGame(Difficulty(1, 2, 1), seed=1)
    state = game.public_state()
    token = CancellationToken()
    assert RandomAgent(5).choose_action(state, token) == RandomAgent(5).choose_action(state, token)

    for column in range(2):
        game.apply_action(Action(ActionType.FLAG, Position(0, column)))
    assert RandomAgent().choose_action(game.public_state(), token).action is None


def test_validation_reports_illegal_actions() -> None:
    game = MinesweeperGame(Difficulty(2, 2, 1), seed=1)
    game.apply_action(Action(ActionType.REVEAL, Position(0, 0)))
    game.apply_action(Action(ActionType.FLAG, Position(1, 1)))
    state = game.public_state()

    def check(kind: ActionType, row: int, column: int) -> str | None:
        return validate_action(state, Action(kind, Position(row, column)))

    assert check(ActionType.REVEAL, 0, 1) is None
    assert check(ActionType.UNFLAG, 1, 1) is None
    assert check(ActionType.CHORD, 0, 0) is None
    assert check(ActionType.REVEAL, 0, 0) == "cell_is_revealed"
    assert check(ActionType.REVEAL, 1, 1) == "cell_is_flagged"
    assert check(ActionType.UNFLAG, 0, 1) == "cell_is_hidden"
    assert check(ActionType.REVEAL, -1, 0) == "position_out_of_bounds"
    assert check(ActionType.REVEAL, 0, 2) == "position_out_of_bounds"
    assert validate_action(state, "reveal") == "malformed_action"
    assert validate_action(state, Action(ActionType.REVEAL, (0, 1))) == "malformed_action"  # type: ignore[arg-type]
    assert check(ActionType.REVEAL, "0", 1) == "malformed_action"  # type: ignore[arg-type]


def test_validation_rejects_actions_after_the_game() -> None:
    game = MinesweeperGame(Difficulty(1, 2, 1), seed=1)
    game.apply_action(Action(ActionType.REVEAL, Position(0, 0)))
    action = Action(ActionType.REVEAL, Position(0, 1))
    assert validate_action(game.public_state(), action) == "game_finished"


def test_token_reports_cancellation_and_deadline() -> None:
    token = CancellationToken()
    assert not token.cancelled
    token.cancel()
    assert token.cancelled and not token.expired

    timed = CancellationToken(0.005)
    sleep(0.01)
    assert timed.cancelled and timed.expired
