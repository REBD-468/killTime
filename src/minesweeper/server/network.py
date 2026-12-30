"""Find this computer on the local network, and let others find it."""

import ipaddress
import json
import logging
import socket
import threading
from dataclasses import dataclass
from time import monotonic

logger = logging.getLogger(__name__)

DEFAULT_PORT = 8765
DISCOVERY_PORT = 8766
_REQUEST = b"KILLTIME-DISCOVER-1"
_APP = "killtime"


@dataclass(frozen=True, slots=True)
class FoundServer:
    name: str
    url: str


def lan_addresses() -> list[str]:
    """Return this computer's IPv4 addresses, the one used for ordinary traffic first."""
    addresses: list[str] = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.0.2.1", 9))  # Only selects a route; nothing is sent.
            addresses.append(probe.getsockname()[0])
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            addresses.append(str(info[4][0]))
    except OSError:
        pass
    usable = []
    for text in dict.fromkeys(addresses):
        address = ipaddress.ip_address(text)
        if not (address.is_loopback or address.is_link_local or address.is_unspecified):
            usable.append(text)
    return usable


class DiscoveryResponder:
    """Answer searches on the local network with this server's name and port."""

    def __init__(self, server_port: int, *, discovery_port: int = DISCOVERY_PORT) -> None:
        self._reply = json.dumps(
            {"app": _APP, "name": socket.gethostname(), "port": server_port}
        ).encode()
        self._port = discovery_port
        self._socket: socket.socket | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> bool:
        """Start answering; without the port, players can still type the address."""
        listener = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            listener.bind(("", self._port))
        except OSError:
            logger.warning("Discovery port %d is in use; automatic search is off", self._port)
            listener.close()
            return False
        listener.settimeout(0.5)
        self._socket = listener
        self._thread = threading.Thread(target=self._run, args=(listener,), daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        listener, self._socket = self._socket, None
        if self._thread is not None:
            self._thread.join(2)
        if listener is not None:
            listener.close()

    def _run(self, listener: socket.socket) -> None:
        while self._socket is listener:
            try:
                data, sender = listener.recvfrom(256)
                if data == _REQUEST:
                    listener.sendto(self._reply, sender)
            except OSError:  # Includes the timeout that lets stop() be noticed.
                continue


def discover(timeout: float = 1.0, *, discovery_port: int = DISCOVERY_PORT) -> list[FoundServer]:
    """Search the local network for servers."""
    targets = ["127.0.0.1", "255.255.255.255"]
    # The general broadcast leaves through one adapter only, so also address each network.
    targets += [f"{address.rsplit('.', 1)[0]}.255" for address in lan_addresses()]
    found: dict[tuple[str, int], FoundServer] = {}
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as searcher:
        searcher.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        for target in dict.fromkeys(targets):
            try:
                searcher.sendto(_REQUEST, (target, discovery_port))
            except OSError:
                continue
        deadline = monotonic() + timeout
        while (remaining := deadline - monotonic()) > 0:
            searcher.settimeout(remaining)
            try:
                data, (host, _) = searcher.recvfrom(1024)
                reply = json.loads(data)
                if reply["app"] != _APP:
                    continue
                name, port = str(reply["name"])[:60], int(reply["port"])
            except TimeoutError:
                break
            except (OSError, ValueError, KeyError, TypeError):
                continue
            # This computer answers on several addresses; one entry is enough.
            key = (name, port)
            if key not in found or found[key].url.startswith("http://127."):
                found[key] = FoundServer(name, f"http://{host}:{port}")
    return sorted(found.values(), key=lambda server: server.name)
