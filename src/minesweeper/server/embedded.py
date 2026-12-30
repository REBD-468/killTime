"""Run the server inside the desktop application."""

import logging
import socket
import threading
from time import monotonic, sleep

import uvicorn

from minesweeper.server.app import create_app
from minesweeper.server.matches import MatchManager
from minesweeper.server.network import DEFAULT_PORT, DiscoveryResponder, lan_addresses

logger = logging.getLogger(__name__)


class EmbeddedServer:
    """A server on a background thread, reachable from the local network."""

    def __init__(self, *, port: int = DEFAULT_PORT, host: str = "0.0.0.0") -> None:
        self._host = host
        self._wanted_port = port
        self._manager = MatchManager()
        self._server: uvicorn.Server | None = None
        self._thread: threading.Thread | None = None
        self._discovery: DiscoveryResponder | None = None
        self.port = 0
        self.urls: list[str] = []

    @property
    def local_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self, timeout: float = 15.0) -> None:
        """Start serving; raise ``OSError`` if that is not possible."""
        listener = self._listen()
        self.port = listener.getsockname()[1]
        self.urls = [f"http://{address}:{self.port}" for address in lan_addresses()]
        # A windowed application has no console, which uvicorn's own logging setup needs.
        config = uvicorn.Config(
            create_app(match_manager=self._manager, public_urls=self.urls),
            log_config=None,
            log_level="warning",
            timeout_graceful_shutdown=1,
        )
        server = uvicorn.Server(config)
        thread = threading.Thread(target=server.run, args=([listener],), daemon=True)
        self._server, self._thread = server, thread
        thread.start()
        deadline = monotonic() + timeout
        while not server.started:
            if not thread.is_alive() or monotonic() > deadline:
                self.stop()
                raise OSError("服务器未能启动")
            sleep(0.02)
        self._discovery = DiscoveryResponder(self.port)
        self._discovery.start()

    def stop(self) -> None:
        if self._discovery is not None:
            self._discovery.stop()
            self._discovery = None
        if self._server is not None:
            self._server.should_exit = True
        if self._thread is not None:
            self._thread.join(5)
            if self._thread.is_alive():
                logger.warning("The server did not stop in time")

    def guest_count(self) -> int:
        """Count the people in all rooms."""
        return sum(
            session.agent is None
            for match in self._manager.list_matches()
            for session in list(match.players.values())
        )

    def _listen(self) -> socket.socket:
        """Take the usual port, or any free one if it is in use."""
        for port in (self._wanted_port, 0):
            listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            exclusive = getattr(socket, "SO_EXCLUSIVEADDRUSE", None)
            if exclusive is not None:  # Windows would otherwise share a port that is in use.
                listener.setsockopt(socket.SOL_SOCKET, exclusive, 1)
            try:
                listener.bind((self._host, port))
            except OSError:
                listener.close()
                if port == 0:
                    raise
                continue
            return listener
        raise OSError("没有可用端口")
