"""Host games for the local network from the desktop application."""

from collections.abc import Callable
from typing import Any

import segno
from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, QTimer, QUrl, Signal
from PySide6.QtGui import QCloseEvent, QDesktopServices, QGuiApplication, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from minesweeper.server.embedded import EmbeddedServer


def qr_pixmap(text: str, scale: int = 6) -> QPixmap:
    """Draw a QR code with the quiet border that scanners need."""
    rows = [list(row) for row in segno.make(text, micro=False).matrix_iter(border=4)]
    image = QImage(len(rows[0]) * scale, len(rows) * scale, QImage.Format.Format_RGB32)
    image.fill(Qt.GlobalColor.white)
    painter = QPainter(image)
    for y, row in enumerate(rows):
        for x, dark in enumerate(row):
            if dark:
                painter.fillRect(x * scale, y * scale, scale, scale, Qt.GlobalColor.black)
    painter.end()
    return QPixmap.fromImage(image)


def confirm_closing(parent: QWidget, people: int) -> bool:
    answer = QMessageBox.question(
        parent, "关闭房间", f"还有 {people} 名玩家在房间里，关闭后所有人都会断开。确定关闭吗？"
    )
    return answer is QMessageBox.StandardButton.Yes


class _Start(QRunnable):
    def __init__(self, server: EmbeddedServer, finished: Any) -> None:
        super().__init__()
        self._server = server
        self._finished = finished

    def run(self) -> None:
        try:
            self._server.start()
        except Exception as error:  # anything that stops the server must reach the player
            self._finished.emit(str(error) or type(error).__name__)
        else:
            self._finished.emit("")


class _Signals(QObject):
    finished = Signal(str)


class HostWindow(QMainWindow):
    """Run the server while this window is open, and show how to join."""

    def __init__(
        self,
        *,
        server: EmbeddedServer | None = None,
        open_client: Callable[[str], None] = lambda url: None,
        open_browser: Callable[[str], object] = lambda url: QDesktopServices.openUrl(QUrl(url)),
        confirm: Callable[[QWidget, int], bool] = confirm_closing,
    ) -> None:
        super().__init__()
        self.setWindowTitle("局域网对战 · 房主")
        self._server = server or EmbeddedServer()
        self._confirm = confirm
        self._signals = _Signals()
        self._signals.finished.connect(self._show_started)
        self._pool = QThreadPool(self)

        self._status = QLabel("正在启动…")
        self._status.setObjectName("hostStatus")
        self._status.setWordWrap(True)
        self._qr = QLabel()
        self._qr.setObjectName("hostQr")
        self._qr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._address_box = QComboBox()
        self._address_box.setObjectName("hostAddress")
        self._address_box.currentTextChanged.connect(self._show_qr)
        self._copy_button = QPushButton("复制网址")
        self._copy_button.clicked.connect(
            lambda: QGuiApplication.clipboard().setText(self._address_box.currentText())
        )
        self._browser_button = QPushButton("在浏览器中玩")
        self._browser_button.setObjectName("hostBrowser")
        self._browser_button.clicked.connect(lambda: open_browser(self._server.local_url))
        self._client_button = QPushButton("用桌面程序玩")
        self._client_button.setObjectName("hostClient")
        self._client_button.clicked.connect(lambda: open_client(self._server.local_url))
        self._people = QLabel()
        self._people.setObjectName("hostPeople")

        address = QHBoxLayout()
        address.addWidget(self._address_box, 1)
        address.addWidget(self._copy_button)
        play = QHBoxLayout()
        play.addWidget(self._browser_button)
        play.addWidget(self._client_button)
        central = QWidget()
        layout = QVBoxLayout(central)
        layout.addWidget(self._status)
        layout.addWidget(self._qr, 1)
        layout.addLayout(address)
        layout.addLayout(play)
        layout.addWidget(self._people)
        self.setCentralWidget(central)
        self.setMinimumWidth(380)

        self._controls = (
            self._address_box,
            self._copy_button,
            self._browser_button,
            self._client_button,
        )
        for control in self._controls:
            control.setEnabled(False)
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._show_people)
        self._pool.start(_Start(self._server, self._signals.finished))

    @property
    def server(self) -> EmbeddedServer:
        return self._server

    @property
    def status_text(self) -> str:
        return self._status.text()

    def closeEvent(self, event: QCloseEvent) -> None:
        people = self._server.guest_count() if self._server.running else 0
        if people and not self._confirm(self, people):
            event.ignore()
            return
        self._timer.stop()
        self._pool.waitForDone(20_000)
        self._server.stop()
        super().closeEvent(event)

    def _show_started(self, error: str) -> None:
        if error:
            self._status.setText(f"启动失败：{error}")
            return
        for control in self._controls:
            control.setEnabled(True)
        if self._server.urls:
            self._status.setText(
                "同一 Wi-Fi 或局域网里的人扫码，或在浏览器打开下面的网址，填昵称就能玩。\n"
                "如果连不上，请在 Windows 防火墙提示中允许“专用网络”，或换一个网址试试。\n"
                "关闭这个窗口后，所有房间都会结束。"
            )
            self._address_box.addItems(self._server.urls)
        else:
            self._status.setText("没有找到局域网连接，目前只能在这台电脑上玩。")
            self._address_box.addItem(self._server.local_url)
        self._show_people()
        self._timer.start()

    def _show_qr(self, url: str) -> None:
        self._qr.setPixmap(qr_pixmap(url))

    def _show_people(self) -> None:
        self._people.setText(f"房间里的玩家：{self._server.guest_count()} 人")
