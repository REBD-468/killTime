"""In-memory account store with salted password hashing and bearer tokens.

The store keeps the surface small on purpose: username/password registration,
password verification and opaque session tokens. Passwords are never stored in
clear text; they are hashed with PBKDF2-HMAC-SHA256 using the standard library,
so no third-party crypto dependency is required.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
from dataclasses import dataclass, field

_PBKDF2_ROUNDS = 200_000
_SALT_BYTES = 16
_TOKEN_BYTES = 24
_MIN_USERNAME = 3
_MAX_USERNAME = 20
_MIN_PASSWORD = 6
_MAX_PASSWORD = 128
_MAX_NICKNAME = 12
_MAX_SESSIONS = 1000


class AccountError(Exception):
    """Raised when an account operation is rejected."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True, slots=True)
class Account:
    """A stored account. The password only exists as a salted hash."""

    username: str
    salt: bytes
    password_hash: bytes


@dataclass(slots=True)
class AccountStore:
    """Thread-safe in-memory account registry and token issuer."""

    _accounts: dict[str, Account] = field(default_factory=dict)
    _tokens: dict[str, str] = field(default_factory=dict)
    _lock: threading.RLock = field(default_factory=threading.RLock)

    def register(self, username: str, password: str) -> None:
        """Create a new account or raise :class:`AccountError`."""
        username = self._validate_username(username)
        self._validate_password(password)
        with self._lock:
            if username in self._accounts:
                raise AccountError("username_taken", "用户名已被占用")
            salt = secrets.token_bytes(_SALT_BYTES)
            self._accounts[username] = Account(
                username=username,
                salt=salt,
                password_hash=self._hash(password, salt),
            )

    def login(self, username: str, password: str) -> str:
        """Verify credentials and return a fresh bearer token."""
        username = self._validate_username(username)
        with self._lock:
            account = self._accounts.get(username)
            if account is None or not self._verify(password, account):
                raise AccountError("invalid_credentials", "用户名或密码错误")
            token = secrets.token_urlsafe(_TOKEN_BYTES)
            self._tokens[token] = username
            return token

    def enter(self, nickname: str) -> tuple[str, str]:
        """Admit a guest without an account; return a token and the name actually given.

        A name that is in use gets a number, so every session is a separate player.
        """
        name = nickname.strip()
        if not 1 <= len(name) <= _MAX_NICKNAME:
            raise AccountError("invalid_nickname", f"昵称长度需在 1 到 {_MAX_NICKNAME} 个字符之间")
        self._validate_characters(name, "昵称")
        with self._lock:
            if len(self._tokens) >= _MAX_SESSIONS:
                raise AccountError("server_full", "服务器人数已满")
            taken = {*self._tokens.values(), *self._accounts}
            unique, number = name, 2
            while unique in taken:
                unique, number = f"{name}{number}", number + 1
            token = secrets.token_urlsafe(_TOKEN_BYTES)
            self._tokens[token] = unique
            return token, unique

    def resolve_token(self, token: str) -> str | None:
        """Return the username for a token, or ``None`` if unknown."""
        with self._lock:
            return self._tokens.get(token)

    def logout(self, token: str) -> None:
        """Invalidate a token if it exists."""
        with self._lock:
            self._tokens.pop(token, None)

    def has_account(self, username: str) -> bool:
        """Return whether an account exists."""
        with self._lock:
            return username in self._accounts

    def _verify(self, password: str, account: Account) -> bool:
        candidate = self._hash(password, account.salt)
        return hmac.compare_digest(candidate, account.password_hash)

    @staticmethod
    def _hash(password: str, salt: bytes) -> bytes:
        return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ROUNDS)

    @staticmethod
    def _validate_username(username: str) -> str:
        cleaned = username.strip()
        if not (_MIN_USERNAME <= len(cleaned) <= _MAX_USERNAME):
            raise AccountError(
                "invalid_username",
                f"用户名长度需在 {_MIN_USERNAME} 到 {_MAX_USERNAME} 个字符之间",
            )
        AccountStore._validate_characters(cleaned, "用户名")
        return cleaned

    @staticmethod
    def _validate_characters(name: str, label: str) -> None:
        if not all(character.isalnum() or character in "_-" for character in name):
            raise AccountError("invalid_username", f"{label}只能包含文字、数字、下划线或连字符")

    @staticmethod
    def _validate_password(password: str) -> None:
        if not (_MIN_PASSWORD <= len(password) <= _MAX_PASSWORD):
            raise AccountError(
                "invalid_password",
                f"密码长度需在 {_MIN_PASSWORD} 到 {_MAX_PASSWORD} 个字符之间",
            )
