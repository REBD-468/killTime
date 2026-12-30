"""Wording shared by the history and replay windows."""

from datetime import datetime

from minesweeper.battle import BattleReason, Side
from minesweeper.core import ActionType
from minesweeper.history import GameMode, GameRecord

ACTION_NAMES = {
    ActionType.REVEAL: "翻开",
    ActionType.FLAG: "插旗",
    ActionType.UNFLAG: "取消旗帜",
    ActionType.CHORD: "快速展开",
}
MODE_NAMES = {GameMode.SOLO: "单机", GameMode.WATCH: "观看 AI", GameMode.BATTLE: "人机对战"}
NEEDS_GUESS = "needs_guess"


def agent_name(name: str | None) -> str:
    return f"{name} AI" if name else "AI"


def side_name(side: Side, record: GameRecord) -> str:
    if side is Side.PLAYER:
        return "你"
    return agent_name(None if record.agent is None else record.agent.name)


def difficulty_name(key: str) -> str:
    names = {"beginner": "初级", "intermediate": "中级", "expert": "高级"}
    if key in names:
        return names[key]
    _, size, mines = key.split(":")
    return f"自定义 {size}/{mines}"


def local_time(started_at: str) -> str:
    return datetime.fromisoformat(started_at).astimezone().strftime("%Y-%m-%d %H:%M:%S")


def result_text(mode: GameMode, winner: Side | None, reason: str) -> str:
    if mode is not GameMode.BATTLE:
        if reason == NEEDS_GUESS:
            return "停在需要猜测"
        return "踩雷" if winner is None else "胜利"
    if reason == BattleReason.TIED.value:
        return "平局"
    if reason == BattleReason.AGENT_FAILED.value:
        return "作废:AI 出错"
    player_won = winner is Side.PLAYER
    detail = {
        BattleReason.EXPLODED.value: "AI 踩雷" if player_won else "你踩雷",
        BattleReason.SURRENDERED.value: "你放弃",
    }.get(reason, "先完成")
    return f"{'你赢了' if player_won else 'AI 获胜'}:{detail}"
