"""Finding servers, and serving from inside the application."""

from __future__ import annotations

import socket

import pytest

from minesweeper.client import ArenaClient, ArenaClientError
from minesweeper.server.embedded import EmbeddedServer
from minesweeper.server.network import DiscoveryResponder, FoundServer, discover, lan_addresses


def free_udp_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.bind(("", 0))
        port: int = probe.getsockname()[1]
        return port


def test_lan_addresses_can_be_shared_with_other_devices() -> None:
    for address in lan_addresses():
        assert not address.startswith(("127.", "169.254.", "0."))


def test_search_finds_a_running_server_and_nothing_after_it_stops() -> None:
    port = free_udp_port()
    responder = DiscoveryResponder(4321, discovery_port=port)
    assert responder.start()
    try:
        found = discover(0.5, discovery_port=port)
        second = DiscoveryResponder(1, discovery_port=port)
        assert not second.start()  # The port is taken, which must not raise.
    finally:
        responder.stop()
    assert len(found) == 1
    assert isinstance(found[0], FoundServer)
    assert found[0].name == socket.gethostname() and found[0].url.endswith(":4321")
    assert discover(0.2, discovery_port=port) == []


def test_unrelated_answers_are_ignored() -> None:
    import threading

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as other:
        other.bind(("", 0))
        port = other.getsockname()[1]

        def answer() -> None:
            _, sender = other.recvfrom(256)
            for reply in (b"\xff\xfe", b"[]", b'{"app": "other"}', b'{"app": "killtime"}'):
                other.sendto(reply, sender)

        thread = threading.Thread(target=answer)
        thread.start()
        assert discover(0.4, discovery_port=port) == []
        thread.join()


def test_embedded_server_serves_stops_and_avoids_a_used_port() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as blocker:
        blocker.bind(("0.0.0.0", 0))
        blocker.listen()
        used = blocker.getsockname()[1]
        server = EmbeddedServer(port=used)
        server.start()
    try:
        assert server.port != used and server.running
        client = ArenaClient(server.local_url)
        assert client.enter("小明") == "小明"
        match_id = client.create_match(9, 9, 10)["match_id"]
        client.add_agent(match_id, "普通", 1.0)
        assert server.guest_count() == 1
        client.remove_player(match_id, "普通 AI")
        client.leave(match_id)
        assert server.guest_count() == 0
    finally:
        server.stop()
    assert not server.running
    with pytest.raises(ArenaClientError):
        client.list_matches()
