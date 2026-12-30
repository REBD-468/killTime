"""Offscreen tests for the online client window rendering (no network)."""

from __future__ import annotations

import json

import pytest
from cells import RIGHT, click
from PySide6.QtCore import QElapsedTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton

from minesweeper.client.arena_client import ArenaClient
from minesweeper.client.host_window import HostWindow
from minesweeper.client.online_window import OnlineWindow
from minesweeper.core import MinesweeperGame, Position
from minesweeper.server.embedded import EmbeddedServer
from minesweeper.server.network import FoundServer
from minesweeper.ui.main_window import MainWindow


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
    assert window.findChild(QPushButton, "enterButton") is not None


def test_snapshot_populates_ranking_table(application: QApplication) -> None:
    window = OnlineWindow(ArenaClient("http://127.0.0.1:9"))
    window._match_id = "m1"
    window._apply_snapshot(_snapshot("m1"))
    table = window._rank_table
    assert table.rowCount() == 2
    assert table.item(0, 1).text() == "alice（房主）"
    assert table.item(0, 3).text() == "50%"
    assert table.item(1, 4).text() == "—"


def test_board_dict_renders_board_widget(application: QApplication) -> None:
    window = OnlineWindow(ArenaClient("http://127.0.0.1:9"))
    window._match_id = "m1"
    window._render_board(_tiny_board())
    assert window._board is not None
    assert window._board.rows == 3 and window._board.columns == 3
    window.show()
    window._stack.setCurrentIndex(2)
    application.processEvents()
    assert window._board.cell_size >= 28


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


def wait_until(condition, timeout_ms: int = 10_000) -> None:
    clock = QElapsedTimer()
    clock.start()
    while not condition():
        assert clock.elapsed() < timeout_ms, "condition was not met in time"
        QTest.qWait(5)


@pytest.fixture(scope="module")
def server():
    server = EmbeddedServer(port=0)
    server.start()
    yield server
    server.stop()


def enter(server: EmbeddedServer, nickname: str) -> OnlineWindow:
    window = OnlineWindow(ArenaClient(server.local_url))
    window.show()
    window._nickname_input.setText(nickname)
    window._enter_button.click()
    wait_until(lambda: window._stack.currentIndex() == 1)
    return window


def players(window: OnlineWindow) -> list[str]:
    table = window._rank_table
    return [table.item(row, 1).text() for row in range(table.rowCount())]


def game_of(server: EmbeddedServer, window: OnlineWindow) -> MinesweeperGame:
    match = server._manager.get_match(window._match_id)
    return match.players[window._client.username].game


def test_two_desktop_players_and_an_agent_share_a_room(
    application: QApplication, server: EmbeddedServer
) -> None:
    host, guest = enter(server, "甲"), enter(server, "乙")
    host._create_button.click()
    wait_until(lambda: host._match_id is not None and host._board is not None)
    guest._refresh_matches()
    wait_until(lambda: guest._matches_list.count() == 1)
    guest._matches_list.setCurrentRow(0)
    guest._join_button.click()
    wait_until(lambda: guest._match_id == host._match_id)
    host._agent_button.click()
    wait_until(lambda: len(players(host)) == len(players(guest)) == 3)
    assert not guest._start_button.isEnabled() and guest._agent_controls.isHidden()

    host._rank_table.selectRow(players(host).index("普通 AI"))
    host._remove_button.click()
    wait_until(lambda: len(players(guest)) == 2)

    host._start_button.click()
    game = game_of(server, host)
    for window in (host, guest):
        wait_until(lambda window=window: window._board.cell_state(Position(4, 4)) == "revealed")
    mine = min(game._mine_positions)
    click(host._board, mine, RIGHT)
    wait_until(lambda: host._board.cell_state(mine) == "flagged")
    assert game.flag_count == 1 and game_of(server, guest).flag_count == 0
    click(host._board, mine, RIGHT)
    wait_until(lambda: host._board.cell_state(mine) == "hidden")
    assert game.flag_count == 0

    guest._socket.abort()  # Simulates a lost connection.
    wait_until(lambda: "重连" in guest._game_status.text())
    wait_until(lambda: guest._game_status.text() == "")
    click(guest._board, mine)
    wait_until(lambda: guest._board.cell_state(mine) == "exploded")

    host._leave_match()
    wait_until(lambda: guest._reset_button.isEnabled())  # The guest is the owner now.
    guest.close()
    wait_until(lambda: server.guest_count() == 0)
    host.close()


def test_removed_player_returns_to_the_lobby(
    application: QApplication, server: EmbeddedServer
) -> None:
    owner = ArenaClient(server.local_url)
    owner.enter("房主")
    match_id = owner.create_match(9, 9, 10)["match_id"]
    window = enter(server, "丙")
    window._enter_match(match_id, window._client.join(match_id))
    wait_until(lambda: window._board is not None)
    owner.remove_player(match_id, "丙")
    wait_until(lambda: window._stack.currentIndex() == 1)
    wait_until(lambda: window._match_id is None)
    window.close()
    owner.leave(match_id)


def test_host_window_shows_how_to_join_and_confirms_closing(application: QApplication) -> None:
    opened: list[str] = []
    answers = [False, True]
    window = HostWindow(
        server=EmbeddedServer(port=0),
        open_client=opened.append,
        open_browser=opened.append,
        confirm=lambda parent, people: answers.pop(0),
    )
    window.show()
    wait_until(lambda: window.server.running and window._client_button.isEnabled())
    assert not window._qr.pixmap().isNull()
    window._browser_button.click()
    window._client_button.click()
    assert opened == [window.server.local_url] * 2

    client = ArenaClient(window.server.local_url)
    client.enter("丁")
    client.create_match(9, 9, 10)
    assert not window.close()
    assert window.server.running
    assert window.close()
    assert not window.server.running and answers == []


def test_host_window_reports_a_failed_start(application: QApplication) -> None:
    class Broken(EmbeddedServer):
        def start(self, timeout: float = 15.0) -> None:
            raise OSError("端口不可用")

    window = HostWindow(server=Broken())
    wait_until(lambda: "端口不可用" in window.status_text)
    assert not window._browser_button.isEnabled()
    window.close()


def test_search_fills_in_the_address(application: QApplication, monkeypatch) -> None:
    found = [FoundServer("书房电脑", "http://192.168.1.4:8765")]
    monkeypatch.setattr("minesweeper.client.online_window.discover", lambda: found)
    window = OnlineWindow()
    window.search()
    wait_until(lambda: window._servers_list.count() == 1)
    assert window._server_input.text() == "http://192.168.1.4:8765"
    found.clear()
    window.search()
    wait_until(lambda: "没有找到" in window._login_status.text())
    window.close()


def test_main_window_opens_and_closes_network_play(application: QApplication, monkeypatch) -> None:
    monkeypatch.setattr("minesweeper.client.online_window.discover", lambda: [])
    main = MainWindow()
    main.set_sound_enabled(False)
    main.show()
    main.open_host()
    host = main.host_window
    wait_until(lambda: host._client_button.isEnabled())
    host._client_button.click()
    assert main.online_window.isVisible()
    assert main.online_window._server_input.text() == host.server.local_url
    main.close()
    assert not host.isVisible() and not main.online_window.isVisible()
    assert not host.server.running
