"""Server-authoritative multiplayer platform for classic Minesweeper (M4).

The server owns every player's :class:`~minesweeper.core.game.MinesweeperGame`
instance. Clients may only submit actions; scores, progress, timing and ranking
are computed by the server and never trusted from the client.
"""

from minesweeper.server.accounts import AccountError, AccountStore
from minesweeper.server.matches import (
    Match,
    MatchError,
    MatchManager,
    MatchStatus,
    PlayerSession,
)

__all__ = [
    "AccountError",
    "AccountStore",
    "Match",
    "MatchError",
    "MatchManager",
    "MatchStatus",
    "PlayerSession",
]
