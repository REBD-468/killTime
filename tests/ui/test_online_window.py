"""Offscreen tests for the online client window rendering (no network)."""

from __future__ import annotations

import json

from PySide6.QtWidgets import QApplication

from minesweeper.client.arena_client import ArenaClient
from minesweeper.client.online_window import OnlineWindow


def _tiny_board() -> dict:
    cells = []
    for row in range(3):
        for column in range(3):
            revealed = (row, column) == (1, 1)
            cells.append(
                {
                    "row": row,
                    "column": column,
                    "state": "revealed" if revealed else "hidden",
                    "adjacent_mines": 2 if revealed else None,
                    "terminal_has_mine": None,
                }
            )
    return {
        "rows": 3,
        "columns": 3,
        "mine_count": 2,
        "remaining_mines": 2,
        "flag_count": 0,
        "revealed_safe_count": 1,
        "status": "active",
        "initialized": True,
        "cells": cells,
    }


def _snapshot(match_id: str) -> dict:
    return {
        "match_id": match_id,
        "owner": "alice",
        "status": "running",
        "rows": 3,
        "columns": 3,
        "mines": 2,
        "seed": 99,
        "player_count": 2,
        "ranking": [
            {"rank": 1, "username": "alice", "status": "active", "progress": 0.5, "elapsed": 1.2},
            {"rank": 2, "username": "bob", "status": "active", "progress": 0.1, "elapsed": None},
        ],
    }


def test_window_starts_on_login_page(application: QApplication) -> None:
    window = OnlineWindow(ArenaClient("http://127.0.0.1:9"))
    assert window._stack.currentIndex() == 0
    assert window.findChild(type(window._login_button)) is not None


def test_snapshot_populates_ranking_table(application: QApplication) -> None:
    window = OnlineWindow(ArenaClient("http://127.0.0.1:9"))
    window._match_id = "m1"
    window._apply_snapshot(_snapshot("m1"))
    table = window._rank_table
    assert table.rowCount() == 2
    assert table.item(0, 1).text() == "alice"
    assert table.item(0, 3).text() == "50%"
    assert table.item(1, 4).text() == "—"


def test_board_dict_renders_board_widget(application: QApplication) -> None:
    window = OnlineWindow(ArenaClient("http://127.0.0.1:9"))
    window._match_id = "m1"
    window._render_board(_tiny_board())
    assert window._board is not None
    assert window._board.rows == 3 and window._board.columns == 3


def test_snapshot_text_ignores_invalid_json(application: QApplication) -> None:
    window = OnlineWindow(ArenaClient("http://127.0.0.1:9"))
    window._match_id = "m1"
    window._on_snapshot_text("not-json")  # must not raise
    window._on_snapshot_text(json.dumps(_snapshot("m1")))
    assert window._rank_table.rowCount() == 2


def test_server_field_repoints_client(application: QApplication) -> None:
    window = OnlineWindow(ArenaClient("http://127.0.0.1:9"))
    window._server_input.setText("http://192.168.1.4:8765")
    window._ensure_client()
    assert window._client.base_url == "http://192.168.1.4:8765"
