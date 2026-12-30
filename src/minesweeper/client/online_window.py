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

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, QUrl, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWebSockets import QWebSocket
from PySide6.QtWidgets import (
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from minesweeper.client.arena_client import (
    ArenaClient,
    ArenaClientError,
    board_to_public_state,
)
from minesweeper.core.models import ActionType, Position
from minesweeper.ui.board_widget import BoardWidget
from minesweeper.ui.window_fit import fit_window

_ACTION_NAMES = {
    ActionType.REVEAL: "reveal",
    ActionType.FLAG: "flag",
    ActionType.CHORD: "chord",
}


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
        self.setWindowTitle("扫雷竞技 · 在线客户端")
        self._client = client or ArenaClient()
        self._pool = pool or QThreadPool.globalInstance()
        self._socket = QWebSocket()
        self._socket.textMessageReceived.connect(self._on_snapshot_text)
        self._match_id: str | None = None
        self._is_owner = False
        self._board: BoardWidget | None = None
        self._inflight: set[_Call] = set()

        self._stack = QStackedWidget()
        self.setCentralWidget(self._stack)
        self._stack.addWidget(self._build_login_page())
        self._stack.addWidget(self._build_lobby_page())
        self._stack.addWidget(self._build_game_page())
        self._stack.setCurrentIndex(0)

    # -- login page ----------------------------------------------------------

    def _build_login_page(self) -> QWidget:
        page = QWidget()
        layout = QFormLayout(page)
        self._server_input = QLineEdit(self._client.base_url)  # editable address
        self._username_input = QLineEdit()
        self._password_input = QLineEdit()
        self._password_input.setEchoMode(QLineEdit.EchoMode.Password)
        layout.addRow("服务器", self._server_input)
        layout.addRow("用户名", self._username_input)
        layout.addRow("密码", self._password_input)

        buttons = QHBoxLayout()
        self._register_button = QPushButton("注册")
        self._login_button = QPushButton("登录")
        self._register_button.setObjectName("registerButton")
        self._login_button.setObjectName("loginButton")
        self._register_button.clicked.connect(self._do_register)
        self._login_button.clicked.connect(self._do_login)
        buttons.addWidget(self._register_button)
        buttons.addWidget(self._login_button)
        layout.addRow(buttons)

        self._login_status = QLabel("")
        self._login_status.setObjectName("loginStatus")
        layout.addRow(self._login_status)
        return page

    def _ensure_client(self) -> None:
        """Repoint the client to the address typed on the login page."""
        url = self._server_input.text().strip()
        if url and url != self._client.base_url:
            old = self._client
            self._client = ArenaClient(url)
            old.close()

    def _do_register(self) -> None:
        self._ensure_client()
        username = self._username_input.text()
        password = self._password_input.text()
        self._login_status.setText("正在注册…")
        self._call(
            lambda: self._client.register(username, password),
            lambda _: self._login_status.setText("注册成功, 请登录"),
            self._login_status.setText,
        )

    def _do_login(self) -> None:
        self._ensure_client()
        username = self._username_input.text()
        password = self._password_input.text()
        self._login_status.setText("正在登录…")

        def task() -> str:
            return self._client.login(username, password)

        self._call(task, self._after_login, self._login_status.setText)

    def _after_login(self, _: object) -> None:
        self._welcome.setText(f"已登录: {self._client.username}")
        self._stack.setCurrentIndex(1)
        self._refresh_matches(None)

    # -- lobby page ----------------------------------------------------------

    def _build_lobby_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        self._welcome = QLabel("")
        layout.addWidget(self._welcome)

        form = QHBoxLayout()
        self._rows_spin = _spin(1, 40, 9)
        self._cols_spin = _spin(1, 60, 9)
        self._mines_spin = _spin(1, 2000, 10)
        form.addWidget(QLabel("行"))
        form.addWidget(self._rows_spin)
        form.addWidget(QLabel("列"))
        form.addWidget(self._cols_spin)
        form.addWidget(QLabel("雷"))
        form.addWidget(self._mines_spin)
        self._create_button = QPushButton("创建比赛")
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
        rows = self._rows_spin.value()
        cols = self._cols_spin.value()
        mines = self._mines_spin.value()
        self._lobby_status.setText("正在创建…")
        self._call(
            lambda: self._client.create_match(rows, cols, mines),
            lambda snap: self._after_create(snap),
            self._lobby_status.setText,
        )

    def _after_create(self, snapshot: object) -> None:
        self._lobby_status.setText("比赛已创建")
        self._refresh_matches(None)

    def _refresh_matches(self, _: object = None) -> None:
        self._call(
            lambda: self._client.list_matches(), self._render_matches, self._lobby_status.setText
        )

    def _render_matches(self, matches: object) -> None:
        assert isinstance(matches, list)
        self._matches_list.clear()
        for match in matches:
            label = (
                f"{match['match_id']} · {match['rows']}x{match['columns']} / "
                f"{match['mines']}雷 · {match['player_count']}人 · {match['status']}"
            )
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, match["match_id"])
            item.setData(Qt.ItemDataRole.UserRole + 1, match["owner"])
            self._matches_list.addItem(item)

    def _do_join(self) -> None:
        item = self._matches_list.currentItem()
        if item is None:
            self._lobby_status.setText("请先选择一个比赛")
            return
        match_id = str(item.data(Qt.ItemDataRole.UserRole))
        owner = str(item.data(Qt.ItemDataRole.UserRole + 1))
        self._is_owner = owner == self._client.username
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
        self._reset_button = QPushButton("重置")
        self._reset_button.clicked.connect(self._do_reset)
        back = QPushButton("返回大厅")
        back.clicked.connect(self._leave_match)
        buttons.addWidget(self._start_button)
        buttons.addWidget(self._reset_button)
        buttons.addWidget(back)
        side.addLayout(buttons)

        self._rank_table = QTableWidget(0, 5)
        self._rank_table.setObjectName("rankTable")
        self._rank_table.setHorizontalHeaderLabels(["#", "玩家", "状态", "进度", "用时"])
        header = self._rank_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        side.addWidget(self._rank_table)

        self._game_status = QLabel("")
        self._game_status.setObjectName("gameStatus")
        side.addWidget(self._game_status)
        layout.addLayout(side, 0)
        return page

    def _enter_match(self, match_id: str, snapshot: object) -> None:
        self._match_id = match_id
        self._start_button.setEnabled(self._is_owner)
        self._reset_button.setEnabled(self._is_owner)
        self._stack.setCurrentIndex(2)
        if isinstance(snapshot, dict):
            self._apply_snapshot(snapshot)
        self._connect_socket(match_id)
        self._refresh_board()

    def _connect_socket(self, match_id: str) -> None:
        self._socket.close()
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
        if isinstance(snapshot, dict):
            self._apply_snapshot(snapshot)
        self._refresh_board()

    def _leave_match(self) -> None:
        self._socket.close()
        self._match_id = None
        self._stack.setCurrentIndex(1)
        self._refresh_matches(None)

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
        self._board.render_state(state)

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
        board.flag_requested.connect(lambda position: self._send_action(ActionType.FLAG, position))
        board.chord_requested.connect(
            lambda position: self._send_action(ActionType.CHORD, position)
        )
        self._board_layout.addWidget(board)
        self._board = board
        fit_window(self, [board])

    def _send_action(self, action_type: ActionType, position: Position) -> None:
        if self._match_id is None:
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
        if not response["accepted"]:
            self._game_status.setText(f"动作被拒绝: {response.get('reason')}")
        else:
            self._game_status.setText("")

    # -- snapshots -----------------------------------------------------------

    def _on_snapshot_text(self, text: str) -> None:
        try:
            snapshot = json.loads(text)
        except ValueError:
            return
        self._apply_snapshot(snapshot)
        # A fresh running match means the server revealed our start cell.
        if snapshot.get("status") == "running" and self._board is None:
            self._refresh_board()

    def _apply_snapshot(self, snapshot: dict[str, Any]) -> None:
        if snapshot.get("match_id") != self._match_id:
            return
        self._game_title.setText(
            f"#{snapshot['match_id']} · {snapshot['rows']}x{snapshot['columns']} / "
            f"{snapshot['mines']}雷 · {snapshot['status']}"
        )
        ranking = snapshot.get("ranking", [])
        self._rank_table.setRowCount(len(ranking))
        for row, entry in enumerate(ranking):
            progress = f"{round(entry['progress'] * 100)}%"
            elapsed = "—" if entry["elapsed"] is None else f"{entry['elapsed']:.1f}s"
            values = [
                str(entry["rank"]),
                entry["username"],
                entry["status"],
                progress,
                elapsed,
            ]
            for column, value in enumerate(values):
                self._rank_table.setItem(row, column, QTableWidgetItem(value))

    # -- helpers -------------------------------------------------------------

    def _call(
        self,
        fn: Callable[[], Any],
        on_done: Callable[[Any], None],
        on_error: Callable[[str], None],
    ) -> None:
        call = _Call(fn)
        self._inflight.add(call)

        def cleanup(_: object = None) -> None:
            self._inflight.discard(call)

        call.signals.done.connect(on_done)
        call.signals.done.connect(cleanup)
        call.signals.failed.connect(on_error)
        call.signals.failed.connect(cleanup)
        self._pool.start(call)

    def closeEvent(self, event: QCloseEvent) -> None:
        self._socket.close()
        super().closeEvent(event)


def _spin(minimum: int, maximum: int, value: int) -> QSpinBox:
    spin = QSpinBox()
    spin.setRange(minimum, maximum)
    spin.setValue(value)
    return spin
