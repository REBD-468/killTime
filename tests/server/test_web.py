"""Tests for the admin / observer web console serving."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_console_page_is_served(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    body = response.text
    assert "扫雷竞技" in body
    # Key hooks the front-end script relies on must be present.
    for marker in ('id="loginBtn"', 'id="matches"', 'id="rankBody"', "/ws/matches/"):
        assert marker in body


def test_console_page_has_no_server_auth_dependency(client: TestClient) -> None:
    # The console itself is public; the APIs it calls enforce auth.
    assert client.get("/").status_code == 200
    assert client.get("/api/matches").status_code == 401
