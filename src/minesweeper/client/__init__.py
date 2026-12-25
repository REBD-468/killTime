"""Online client for the Minesweeper competitive arena.

The package is split so the networking is testable without Qt:

* :mod:`minesweeper.client.arena_client` is a headless HTTP client.
* :mod:`minesweeper.client.online_window` is the PySide6 online UI built on top.
"""

from minesweeper.client.arena_client import (
    ArenaClient,
    ArenaClientError,
    board_to_public_state,
)

__all__ = ["ArenaClient", "ArenaClientError", "board_to_public_state"]
