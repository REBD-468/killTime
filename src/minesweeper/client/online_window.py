"""PySide6 online client for the competitive Minesweeper arena.

Rendering reuses the single-player :class:`BoardWidget`; the board is driven
entirely by authoritative snapshots returned from the server. REST calls run on
a :class:`QThreadPool` so the UI never blocks, and a :class:`QWebSocket` streams
the live scoreboard.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, QTimer, QUrl, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtNetwork import QNetworkProxy
from PySide6.QtWebSockets import QWebSocket
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from minesweeper.ai import AGENT_LEVELS
from minesweeper.client.arena_client import (
    ArenaClient,
    ArenaClientError,
    board_to_public_state,
)
from minesweeper.core import (
    BEGINNER,
    EXPERT,
    INTERMEDIATE,
    ActionType,
    CellState,
    Difficulty,
    Position,
)
from minesweeper.server.network import FoundServer, discover
from minesweeper.ui.board_widget import BoardWidget
from minesweeper.ui.window_fit import fit_window

_ACTION_NAMES = {
    ActionType.REVEAL: "reveal",
    ActionType.FLAG: "flag",
    ActionType.UNFLAG: "unflag",
    ActionType.CHORD: "chord",
}
_MATCH_STATUS = {"lobby": "等待开始", "running": "进行中", "finished": "已结束"}
_PLAYER_STATUS = {"ready": "准备", "active": "进行中", "won": "完成", "lost": "踩雷"}
_BOARDS = (("初级", BEGINNER), ("中级", INTERMEDIATE), ("高级", EXPERT))
_AGENT_SPEEDS = (0.5, 1.0, 2.0, 3.0, 5.0)
_RECONNECT_MS = 2000


class _CallSignals(QObject):
    done = Signal(object)
    failed = Signal(str)


class _Call(QRunnable):
    """Run a blocking callable off the UI thread and report via signals."""

    def __init__(self, fn: Callable[[], Any]) -> None:
        super().__init__()
        self._fn = fn
        self.signals = _CallSignals()

    def run(self) -> None:
        try:
            result = self._fn()
        except ArenaClientError as error:
            self.signals.failed.emit(error.message)
        except Exception as error:  # a worker crash must surface, not abort the app
            self.signals.failed.emit(str(error))
        else:
            self.signals.done.emit(result)


class OnlineWindow(QMainWindow):
    """Login, lobby and online board for the competitive arena."""

    def __init__(
        self,
        client: ArenaClient | None = None,
        *,
        pool: QThreadPool | None = None,
    ) -> None:
        super().__init__()
        self.setWindowTitle("局域网对战")
        self._client = client or ArenaClient()
        # One thread sends everything in order, so quick clicks cannot overtake each other.
        self._pool = pool or QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._search_pool = QThreadPool(self)
        self._socket = QWebSocket()
        self._socket.setProxy(QNetworkProxy(QNetworkProxy.ProxyType.NoProxy))
        self._socket.textMessageReceived.connect(self._on_snapshot_text)
        self._socket.disconnected.connect(self._on_disconnected)
        self._reconnect_timer = QTimer(self)
        self._reconnect_timer.setSingleShot(True)
        self._reconnect_timer.setInterval(_RECONNECT_MS)
        self._reconnect_timer.timeout.connect(self._reconnect)
        self._round: int | None = None
        self._match_id: str | None = None
        self._running = False
        self._board: BoardWidget | None = None
        self._inflight: set[_Call] = set()

        self._stack = QStackedWidget()
        self.setCentralWidget(self._stack)
        self._stack.addWidget(self._build_login_page())
        self._stack.addWidget(self._build_lobby_page())
        self._stack.addWidget(self._build_game_page())
        self._stack.setCurrentIndex(0)

    # -- entry page ----------------------------------------------------------

    def _build_login_page(self) -> QWidget:
        page = QWidget()
        layout = QFormLayout(page)
        self._nickname_input = QLineEdit()
        self._nickname_input.setObjectName("nicknameInput")
        self._nickname_input.setMaxLength(12)
        self._nickname_input.returnPressed.connect(self._do_enter)
        self._server_input = QLineEdit(self._client.base_url)  # editable address
        self._servers_list = QListWidget()
        self._servers_list.setObjectName("serversList")
        self._servers_list.itemClicked.connect(
            lambda item: self._server_input.setText(item.data(Qt.ItemDataRole.UserRole))
        )
        self._search_button = QPushButton("重新搜索")
        self._search_button.clicked.connect(lambda: self.search())
        self._enter_button = QPushButton("进入")
        self._enter_button.setObjectName("enterButton")
        self._enter_button.clicked.connect(self._do_enter)
        layout.addRow("昵称", self._nickname_input)
        layout.addRow("附近的房主", self._servers_list)
        layout.addRow("", self._search_button)
        layout.addRow("地址", self._server_input)
        layout.addRow(self._enter_button)
        self._login_status = QLabel("")
        self._login_status.setObjectName("loginStatus")
        layout.addRow(self._login_status)
        return page

    def search(self) -> None:
        """Look for servers on the local network."""
        self._search_button.setEnabled(False)
        self._login_status.setText("正在搜索同一网络里的房主…")

        def done(servers: list[FoundServer]) -> None:
            self._search_button.setEnabled(True)
            self._servers_list.clear()
            for server in servers:
                item = QListWidgetItem(f"{server.name}  {server.url}")
                item.setData(Qt.ItemDataRole.UserRole, server.url)
                self._servers_list.addItem(item)
            if servers:
                self._servers_list.setCurrentRow(0)
                self._server_input.setText(servers[0].url)
            self._login_status.setText("" if servers else "没有找到，可以直接填写房主显示的地址")

        def failed(message: str) -> None:
            self._search_button.setEnabled(True)
            self._login_status.setText(message)

        self._call(discover, done, failed, pool=self._search_pool)

    def _ensure_client(self) -> None:
        """Repoint the client to the address typed on the entry page."""
        url = self._server_input.text().strip()
        if url and url != self._client.base_url:
            old = self._client
            self._client = ArenaClient(url)
            old.close()

    def _do_enter(self) -> None:
        self._ensure_client()
        client, nickname = self._client, self._nickname_input.text()
        self._login_status.setText("正在进入…")
        self._call(lambda: client.enter(nickname), self._after_login, self._login_status.setText)

    def _after_login(self, _: object) -> None:
        self._login_status.setText("")
        self._welcome.setText(f"昵称：{self._client.username}")
        self._stack.setCurrentIndex(1)
        self._refresh_matches(None)

    # -- lobby page ----------------------------------------------------------

    def _build_lobby_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        self._welcome = QLabel("")
        layout.addWidget(self._welcome)

        form = QHBoxLayout()
        self._difficulty_box = QComboBox()
        self._difficulty_box.setObjectName("onlineDifficulty")
        for label, difficulty in _BOARDS:
            self._difficulty_box.addItem(
                f"{label} {difficulty.rows}x{difficulty.columns} / {difficulty.mines} 雷",
                difficulty,
            )
        form.addWidget(self._difficulty_box, 1)
        self._create_button = QPushButton("创建房间")
        self._create_button.setObjectName("createButton")
        self._create_button.clicked.connect(self._do_create)
        form.addWidget(self._create_button)
        layout.addLayout(form)

        self._matches_list = QListWidget()
        self._matches_list.setObjectName("matchesList")
        layout.addWidget(self._matches_list)

        controls = QHBoxLayout()
        refresh = QPushButton("刷新列表")
        refresh.clicked.connect(self._refresh_matches)
        self._join_button = QPushButton("加入并进入")
        self._join_button.setObjectName("joinButton")
        self._join_button.clicked.connect(self._do_join)
        controls.addWidget(refresh)
        controls.addWidget(self._join_button)
        layout.addLayout(controls)

        self._lobby_status = QLabel("")
        self._lobby_status.setObjectName("lobbyStatus")
        layout.addWidget(self._lobby_status)
        return page

    def _do_create(self) -> None:
        board: Difficulty = self._difficulty_box.currentData()
        client = self._client
        self._lobby_status.setText("正在创建…")
        self._call(
            lambda: client.create_match(board.rows, board.columns, board.mines, name=board.name),
            lambda snapshot: self._enter_match(snapshot["match_id"], snapshot),
            self._lobby_status.setText,
        )

    def _refresh_matches(self, _: object = None) -> None:
        self._call(
            lambda: self._client.list_matches(), self._render_matches, self._lobby_status.setText
        )

    def _render_matches(self, matches: object) -> None:
        assert isinstance(matches, list)
        self._matches_list.clear()
        for match in matches:
            status = _MATCH_STATUS[match["status"]]
            label = (
                f"{match['owner']} 的房间 · {match['rows']}x{match['columns']} / "
                f"{match['mines']} 雷 · {match['player_count']} 人 · {status}"
            )
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, match["match_id"])
            self._matches_list.addItem(item)

    def _do_join(self) -> None:
        item = self._matches_list.currentItem()
        if item is None:
            self._lobby_status.setText("请先选择一个房间")
            return
        match_id = str(item.data(Qt.ItemDataRole.UserRole))
        self._lobby_status.setText("正在加入…")
        self._call(
            lambda: self._client.join(match_id),
            lambda snap: self._enter_match(match_id, snap),
            self._lobby_status.setText,
        )

    # -- game page -----------------------------------------------------------

    def _build_game_page(self) -> QWidget:
        page = QWidget()
        layout = QHBoxLayout(page)
        self._board_host = QWidget()
        self._board_layout = QVBoxLayout(self._board_host)
        layout.addWidget(self._board_host, 1)

        side = QVBoxLayout()
        self._game_title = QLabel("")
        self._game_title.setObjectName("gameTitle")
        side.addWidget(self._game_title)

        buttons = QHBoxLayout()
        self._start_button = QPushButton("开始")
        self._start_button.setObjectName("startButton")
        self._start_button.clicked.connect(self._do_start)
        self._reset_button = QPushButton("再来一局")
        self._reset_button.clicked.connect(self._do_reset)
        back = QPushButton("离开房间")
        back.clicked.connect(self._leave_match)
        buttons.addWidget(self._start_button)
        buttons.addWidget(self._reset_button)
        buttons.addWidget(back)
        side.addLayout(buttons)

        self._agent_controls = QWidget()
        agents = QHBoxLayout(self._agent_controls)
        agents.setContentsMargins(0, 0, 0, 0)
        self._agent_level = QComboBox()
        self._agent_level.addItems(list(AGENT_LEVELS))
        self._agent_level.setCurrentText("普通")
        self._agent_speed = QComboBox()
        for speed in _AGENT_SPEEDS:
            self._agent_speed.addItem(f"{speed:g} 步/秒", speed)
        self._agent_speed.setCurrentIndex(_AGENT_SPEEDS.index(1.0))
        self._agent_button = QPushButton("加入 AI")
        self._agent_button.setObjectName("agentButton")
        self._agent_button.clicked.connect(self._do_add_agent)
        self._remove_button = QPushButton("移除所选")
        self._remove_button.setObjectName("removeButton")
        self._remove_button.clicked.connect(self._do_remove)
        for widget in (
            self._agent_level,
            self._agent_speed,
            self._agent_button,
            self._remove_button,
        ):
            agents.addWidget(widget)
        side.addWidget(self._agent_controls)

        self._rank_table = QTableWidget(0, 5)
        self._rank_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._rank_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._rank_table.verticalHeader().hide()
        self._rank_table.setObjectName("rankTable")
        self._rank_table.setHorizontalHeaderLabels(["#", "玩家", "状态", "进度", "用时"])
        header = self._rank_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self._rank_table.setMinimumWidth(340)
        side.addWidget(self._rank_table)

        self._game_status = QLabel("")
        self._game_status.setObjectName("gameStatus")
        side.addWidget(self._game_status)
        layout.addLayout(side, 0)
        return page

    def _enter_match(self, match_id: str, snapshot: object) -> None:
        self._match_id = match_id
        self._round = None
        self._game_status.setText("")
        self._stack.setCurrentIndex(2)
        if isinstance(snapshot, dict):
            self._apply_snapshot(snapshot)
        self._connect_socket(match_id)

    def _on_disconnected(self) -> None:
        if self._match_id is not None:
            self._game_status.setText("连接已断开，正在重连…")
            self._reconnect_timer.start()

    def _reconnect(self) -> None:
        if self._match_id is None:
            return
        client, match_id = self._client, self._match_id

        def done(snapshot: dict[str, Any]) -> None:
            if self._match_id != match_id:
                return
            self._game_status.setText("")
            self._apply_snapshot(snapshot)
            if self._match_id is not None:
                self._refresh_board()
                self._socket.open(QUrl(client.websocket_url(match_id)))

        def failed(message: str) -> None:
            if self._match_id == match_id:
                self._game_status.setText(f"正在重连…（{message}）")
                self._reconnect_timer.start()

        self._call(lambda: client.get_match(match_id), done, failed)

    def _do_add_agent(self) -> None:
        if self._match_id is None:
            return
        client, match_id = self._client, self._match_id
        level, speed = self._agent_level.currentText(), self._agent_speed.currentData()
        self._call(
            lambda: client.add_agent(match_id, level, speed),
            self._apply_snapshot,
            self._game_status.setText,
        )

    def _do_remove(self) -> None:
        item = self._rank_table.item(self._rank_table.currentRow(), 1)
        if self._match_id is None or item is None:
            self._game_status.setText("请先在列表中选择玩家")
            return
        client, match_id = self._client, self._match_id
        name = item.data(Qt.ItemDataRole.UserRole)
        if name == client.username:
            self._game_status.setText("要自己退出，请点“离开房间”")
            return
        self._call(
            lambda: client.remove_player(match_id, name),
            lambda _: None,
            self._game_status.setText,
        )

    def _connect_socket(self, match_id: str) -> None:
        self._reconnect_timer.stop()
        self._socket.blockSignals(True)
        self._socket.abort()
        self._socket.blockSignals(False)
        self._socket.open(QUrl(self._client.websocket_url(match_id)))

    def _do_start(self) -> None:
        if self._match_id is None:
            return
        match_id = self._match_id
        self._game_status.setText("正在开始…")
        self._call(
            lambda: self._client.start(match_id),
            lambda snap: self._on_control_result(snap),
            self._game_status.setText,
        )

    def _do_reset(self) -> None:
        if self._match_id is None:
            return
        match_id = self._match_id
        self._game_status.setText("正在重置…")
        self._call(
            lambda: self._client.reset(match_id),
            lambda snap: self._on_control_result(snap),
            self._game_status.setText,
        )

    def _on_control_result(self, snapshot: object) -> None:
        self._game_status.setText("")
        if isinstance(snapshot, dict):
            self._apply_snapshot(snapshot)

    def _leave_match(self) -> None:
        if self._match_id is None:
            return
        client, match_id = self._client, self._match_id
        self._show_lobby()
        self._call(
            lambda: client.leave(match_id),
            self._refresh_matches,
            lambda _: self._refresh_matches(),  # The room is gone either way.
        )

    def _show_lobby(self, message: str = "") -> None:
        self._match_id = None
        self._reconnect_timer.stop()
        self._socket.close()
        self._stack.setCurrentIndex(1)
        self._lobby_status.setText(message)
        self._refresh_matches()

    def _refresh_board(self) -> None:
        if self._match_id is None:
            return
        match_id = self._match_id
        self._call(
            lambda: self._client.get_board(match_id), self._render_board, self._game_status.setText
        )

    def _render_board(self, board: object) -> None:
        if not isinstance(board, dict):
            return
        state = board_to_public_state(board)
        if (
            self._board is None
            or self._board.rows != state.rows
            or self._board.columns != state.columns
        ):
            self._install_board(state.rows, state.columns)
        assert self._board is not None
        exploded = next(
            (
                cell.position
                for row in state.cells
                for cell in row
                if cell.state is CellState.REVEALED and cell.terminal_has_mine
            ),
            None,
        )
        self._board.render_state(state, exploded=exploded)

    def _install_board(self, rows: int, columns: int) -> None:
        while self._board_layout.count():
            item = self._board_layout.takeAt(0)
            if item is None:
                break
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        board = BoardWidget(rows, columns)
        board.reveal_requested.connect(
            lambda position: self._send_action(ActionType.REVEAL, position)
        )
        board.flag_requested.connect(self._toggle_flag)
        board.chord_requested.connect(
            lambda position: self._send_action(ActionType.CHORD, position)
        )
        self._board_layout.addWidget(board)
        self._board = board
        board.show()  # Layouts leave out a new widget until it is shown.
        fit_window(self, [board])

    def _toggle_flag(self, position: Position) -> None:
        assert self._board is not None
        flagged = self._board.cell_state(position) == "flagged"
        self._send_action(ActionType.UNFLAG if flagged else ActionType.FLAG, position)

    def _send_action(self, action_type: ActionType, position: Position) -> None:
        if self._match_id is None or not self._running:
            return
        match_id = self._match_id
        name = _ACTION_NAMES[action_type]
        self._call(
            lambda: self._client.submit_action(match_id, name, position.row, position.column),
            self._on_action_result,
            self._game_status.setText,
        )

    def _on_action_result(self, response: object) -> None:
        if not isinstance(response, dict):
            return
        self._render_board(response["board"])
        self._apply_snapshot(response["snapshot"])

    # -- snapshots -----------------------------------------------------------

    def _on_snapshot_text(self, text: str) -> None:
        try:
            snapshot = json.loads(text)
        except ValueError:
            return
        self._apply_snapshot(snapshot)

    def _apply_snapshot(self, snapshot: dict[str, Any]) -> None:
        if snapshot.get("match_id") != self._match_id:
            return
        ranking = snapshot.get("ranking", [])
        names = [entry["username"] for entry in ranking]
        if self._client.username is not None and self._client.username not in names:
            self._show_lobby("你已离开该房间")
            return
        status = snapshot["status"]
        self._running = status == "running"
        self._game_title.setText(
            f"{snapshot['owner']} 的房间 · {snapshot['rows']}x{snapshot['columns']} / "
            f"{snapshot['mines']} 雷 · {_MATCH_STATUS[status]}"
        )
        owner = snapshot["owner"] == self._client.username
        self._start_button.setEnabled(owner and status == "lobby")
        self._reset_button.setEnabled(owner and status != "lobby")
        self._agent_controls.setVisible(owner and status == "lobby")
        self._rank_table.setRowCount(len(ranking))
        for row, entry in enumerate(ranking):
            name = entry["username"]
            marks = [
                text
                for text, applies in (
                    ("你", name == self._client.username),
                    ("房主", name == snapshot["owner"]),
                    ("离线", not entry.get("connected", True)),
                )
                if applies
            ]
            elapsed = entry["elapsed"]
            values = [
                str(entry["rank"]),
                name + (f"（{'，'.join(marks)}）" if marks else ""),
                _PLAYER_STATUS[entry["status"]],
                f"{int(entry['progress'] * 100)}%",
                "—" if elapsed is None else f"{elapsed:.1f} 秒",
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(Qt.ItemDataRole.UserRole, name)
                self._rank_table.setItem(row, column, item)
        if snapshot.get("round") != self._round:  # A start or reset dealt new boards.
            self._round = snapshot.get("round")
            self._refresh_board()

    # -- helpers -------------------------------------------------------------

    def _call(
        self,
        fn: Callable[[], Any],
        on_done: Callable[[Any], None],
        on_error: Callable[[str], None],
        *,
        pool: QThreadPool | None = None,
    ) -> None:
        call = _Call(fn)
        self._inflight.add(call)

        def cleanup(_: object = None) -> None:
            self._inflight.discard(call)

        call.signals.done.connect(on_done)
        call.signals.done.connect(cleanup)
        call.signals.failed.connect(on_error)
        call.signals.failed.connect(cleanup)
        (pool or self._pool).start(call)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._match_id is not None:
            client, match_id = self._client, self._match_id
            self._match_id = None
            self._call(lambda: client.leave(match_id), lambda _: None, lambda _: None)
        self._reconnect_timer.stop()
        self._socket.close()
        self._pool.waitForDone(3000)
        self._search_pool.waitForDone(3000)
        super().closeEvent(event)
