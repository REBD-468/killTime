import json
from dataclasses import replace
from pathlib import Path

import pytest

from minesweeper.ai import (
    CancellationToken,
    EasyAgent,
    ExpertAgent,
    LogicAgent,
    MinesweeperAgent,
    RandomAgent,
)
from minesweeper.battle import RULES_VERSION, BattleConfig, BattleMatch, Side
from minesweeper.core import (
    BEGINNER,
    EXPERT,
    Action,
    ActionType,
    Difficulty,
    GameStatus,
    MinesweeperGame,
    Position,
)
from minesweeper.history import (
    SCHEMA_VERSION,
    AgentInfo,
    GameMode,
    GameRecord,
    GameRecorder,
    RecordError,
    Replay,
    ReplayError,
    record_battle,
    verify_record,
)

V1_BATTLE = Path(__file__).with_name("battle_v1.json")


class FakeClock:
    now = 50.0

    def __call__(self) -> float:
        return self.now


def play(agent: MinesweeperAgent, difficulty: Difficulty = BEGINNER, seed: int = 1) -> GameRecord:
    clock = FakeClock()
    game = MinesweeperGame(difficulty, seed=seed)
    recorder = GameRecorder(Side.AGENT, clock=clock)
    reason = "needs_guess"
    while game.status in {GameStatus.READY, GameStatus.ACTIVE}:
        clock.now += 0.5
        decision = agent.choose_action(game.public_state(), CancellationToken())
        if decision.action is None:
            break
        result = game.apply_action(decision.action)
        recorder.add(decision.action, result.status_after, decision.guess)
        reason = "completed" if result.status_after is GameStatus.WON else "exploded"
    return recorder.finish(game, reason, AgentInfo(agent.name))


def reload(record: GameRecord) -> GameRecord:
    return GameRecord.from_json(json.loads(json.dumps(record.to_json())))


@pytest.mark.parametrize("agent", [RandomAgent(3), EasyAgent(3), LogicAgent(), ExpertAgent()])
@pytest.mark.parametrize("seed", range(6))
def test_saved_games_replay_to_the_same_board(agent: MinesweeperAgent, seed: int) -> None:
    difficulty = EXPERT if seed == 0 else BEGINNER
    record = play(agent, difficulty, seed)
    restored = reload(record)
    assert restored.to_json() == record.to_json()
    assert restored.mode is GameMode.WATCH
    verify_record(restored)


def test_battle_record_replays_both_sides() -> None:
    clock = FakeClock()
    match = BattleMatch(BattleConfig(BEGINNER, 4, "专家", 2.0, 1.0), clock=clock)
    match.begin()
    agent, token = ExpertAgent(), CancellationToken()
    with pytest.raises(ValueError, match="not finished"):
        record_battle(match)
    for _ in range(3):
        for side in Side:
            clock.now += 0.25
            decision = agent.choose_action(match.public_state(side), token)
            match.apply(side, decision.action, guess=decision.guess)
    match.surrender(Side.PLAYER)
    record = reload(record_battle(match))
    verify_record(record)
    assert record.opening == Position(4, 4)
    assert record.reason == "surrendered"
    assert [entry.elapsed for entry in record.actions] == [0.25 * n for n in range(1, 7)]
    assert record.agent == AgentInfo("专家", actions_per_second=2.0, think_seconds=1.0)


def test_battle_log_written_before_the_history_database_still_replays() -> None:
    raw = json.loads(V1_BATTLE.read_text(encoding="utf-8"))
    assert raw["schema_version"] == 1 and "guess" not in raw["actions"][0]
    record = GameRecord.from_json(raw)
    verify_record(record)
    assert record.agent.version is None
    assert all(entry.guess is None for entry in record.actions)
    assert record.to_json()["schema_version"] == SCHEMA_VERSION


def test_invalid_and_newer_records_are_refused() -> None:
    good = play(LogicAgent()).to_json()
    broken = [
        None,
        [],
        {},
        good | {"schema_version": SCHEMA_VERSION + 1},
        good | {"schema_version": "2"},
        good | {"mode": "chess"},
        good | {"actions": [{"side": "agent"}]},
        good | {"board": good["board"] | {"rows": 0}},
    ]
    for raw in broken:
        with pytest.raises(RecordError):
            GameRecord.from_json(raw)


def test_recorder_times_from_first_reveal_without_pauses() -> None:
    clock = FakeClock()
    game = MinesweeperGame(BEGINNER, seed=1)
    recorder = GameRecorder(Side.PLAYER, clock=clock)

    def act(kind: ActionType, position: Position) -> None:
        action = Action(kind, position)
        recorder.add(action, game.apply_action(action).status_after)

    act(ActionType.FLAG, Position(0, 0))
    act(ActionType.UNFLAG, Position(0, 0))
    clock.now += 30
    act(ActionType.REVEAL, Position(4, 4))
    clock.now += 2
    recorder.pause()
    recorder.pause()
    clock.now += 100
    recorder.resume()
    recorder.resume()
    clock.now += 1
    while game.status is GameStatus.ACTIVE:
        state = game.public_state()
        hidden = next(
            cell.position
            for row in state.cells
            for cell in row
            if cell.adjacent_mines is None and cell.position not in game._mine_positions
        )
        act(ActionType.REVEAL, hidden)
    record = recorder.finish(game, "completed", None)
    assert [entry.elapsed for entry in record.actions[:4]] == [0, 0, 0, 3]
    assert record.mode is GameMode.SOLO and record.winner is Side.PLAYER
    verify_record(reload(record))


def test_games_that_could_not_be_replayed_are_not_recorded() -> None:
    with pytest.raises(ValueError):
        GameRecorder(Side.PLAYER).finish(MinesweeperGame(BEGINNER, seed=1), "completed", None)
    game, recorder = MinesweeperGame(BEGINNER), GameRecorder(Side.PLAYER)
    action = Action(ActionType.REVEAL, Position(0, 0))
    recorder.add(action, game.apply_action(action).status_after)
    with pytest.raises(ValueError):
        recorder.finish(game, "completed", None)


def test_seeking_in_any_order_matches_playing_forward() -> None:
    record = play(ExpertAgent(), seed=5)
    replay = Replay(record)
    forward = [replay.state(Side.AGENT)]
    while replay.step():
        forward.append(replay.state(Side.AGENT))
    assert len(forward) == replay.length + 1
    assert replay.elapsed(Side.AGENT) == record.sides[Side.AGENT].elapsed
    for position in (0, replay.length, 3, 1, replay.length - 1, 2):
        replay.seek(position)
        assert replay.position == position
        assert replay.state(Side.AGENT) == forward[position]
    replay.seek(-5)
    assert replay.position == 0 and replay.last_action is None
    replay.seek(10_000)
    assert replay.position == replay.length


def test_replay_detects_altered_records() -> None:
    record = play(ExpertAgent(), seed=5)
    side = record.sides[Side.AGENT]
    altered = [
        replace(record, seed=record.seed + 1),
        replace(record, actions=record.actions[:-1]),
        replace(record, actions=record.actions[1:]),
        replace(record, sides={Side.AGENT: replace(side, digest="0" * 64)}),
        replace(record, sides={Side.AGENT: replace(side, progress=0.5)}),
        replace(record, sides={Side.PLAYER: side}),
        replace(record, rules_version=RULES_VERSION + 1),
    ]
    for item in altered:
        with pytest.raises(ReplayError):
            verify_record(item)
