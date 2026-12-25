"""Account store unit tests."""

from __future__ import annotations

import pytest

from minesweeper.server.accounts import AccountError, AccountStore


def test_register_and_login_issues_token() -> None:
    store = AccountStore()
    store.register("alice", "secret123")
    token = store.login("alice", "secret123")
    assert store.resolve_token(token) == "alice"


def test_register_rejects_duplicate_username() -> None:
    store = AccountStore()
    store.register("alice", "secret123")
    with pytest.raises(AccountError) as info:
        store.register("alice", "another1")
    assert info.value.code == "username_taken"


def test_login_rejects_wrong_password() -> None:
    store = AccountStore()
    store.register("alice", "secret123")
    with pytest.raises(AccountError) as info:
        store.login("alice", "wrongpass")
    assert info.value.code == "invalid_credentials"


def test_login_unknown_user_is_rejected() -> None:
    store = AccountStore()
    with pytest.raises(AccountError) as info:
        store.login("ghost", "secret123")
    assert info.value.code == "invalid_credentials"


def test_password_is_not_stored_in_clear_text() -> None:
    store = AccountStore()
    store.register("alice", "secret123")
    account = store._accounts["alice"]  # white-box check: password is hashed
    assert b"secret123" not in account.password_hash
    assert account.password_hash != b"secret123"


@pytest.mark.parametrize("username", ["ab", "x" * 21, "bad name", "bad!"])
def test_invalid_usernames_rejected(username: str) -> None:
    store = AccountStore()
    with pytest.raises(AccountError) as info:
        store.register(username, "secret123")
    assert info.value.code == "invalid_username"


@pytest.mark.parametrize("password", ["short", "x" * 129])
def test_invalid_passwords_rejected(password: str) -> None:
    store = AccountStore()
    with pytest.raises(AccountError) as info:
        store.register("alice", password)
    assert info.value.code == "invalid_password"


def test_logout_invalidates_token() -> None:
    store = AccountStore()
    store.register("alice", "secret123")
    token = store.login("alice", "secret123")
    store.logout(token)
    assert store.resolve_token(token) is None
