"""Local authentication for the synthetic demo.

Only password verifiers and hashes of session tokens are stored in the runtime
SQLite database. The public demo accounts are intentionally non-secret.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path


PBKDF2_ITERATIONS = 310_000
MAX_ACTIVE_SESSIONS_PER_USER = 32
USERNAME_PATTERN = re.compile(r"^[a-z0-9._-]{3,64}$")
DEMO_PASSWORD = "demo-access-2026"


class UserConfigurationError(ValueError):
    """Raised when a local demo user cannot be configured safely."""


@dataclass(frozen=True, slots=True)
class AuthenticatedUser:
    id: int
    username: str
    display_name: str
    role: str
    seller_code: int | None

    def public_dict(self) -> dict[str, str | int | None]:
        return {
            "username": self.username,
            "display_name": self.display_name,
            "role": self.role,
            "seller_code": self.seller_code,
        }


@dataclass(frozen=True, slots=True)
class DemoAccount:
    username: str
    display_name: str
    role: str
    seller_code: int | None
    password: str = DEMO_PASSWORD

    def public_dict(self) -> dict[str, str | int | None]:
        return {
            "username": self.username,
            "password": self.password,
            "display_name": self.display_name,
            "role": self.role,
            "seller_code": self.seller_code,
        }


DEMO_ACCOUNTS: tuple[DemoAccount, ...] = (
    DemoAccount(
        username="demo.admin",
        display_name="Gestão Demo",
        role="admin",
        seller_code=None,
    ),
    DemoAccount(
        username="demo.seller",
        display_name="Alex Lima (Demo)",
        role="seller",
        seller_code=7101,
    ),
)


def public_demo_accounts() -> list[dict[str, str | int | None]]:
    return [account.public_dict() for account in DEMO_ACCOUNTS]


class PasswordHasher:
    algorithm = "pbkdf2_sha256"

    def __init__(self, iterations: int = PBKDF2_ITERATIONS):
        if iterations < 1:
            raise ValueError("A quantidade de iterações deve ser positiva.")
        self.iterations = iterations

    def hash(self, password: str) -> str:
        password_bytes = self._password_bytes(password)
        salt = secrets.token_bytes(16)
        digest = hashlib.pbkdf2_hmac(
            "sha256", password_bytes, salt, self.iterations
        )
        return "$".join(
            (
                self.algorithm,
                str(self.iterations),
                self._encode(salt),
                self._encode(digest),
            )
        )

    def verify(self, password: str, encoded: str) -> bool:
        try:
            algorithm, iterations_text, salt_text, digest_text = encoded.split(
                "$", 3
            )
            if algorithm != self.algorithm:
                return False
            iterations = int(iterations_text)
            if iterations < 1:
                return False
            salt = self._decode(salt_text)
            expected = self._decode(digest_text)
            candidate = hashlib.pbkdf2_hmac(
                "sha256", self._password_bytes(password), salt, iterations
            )
            return hmac.compare_digest(candidate, expected)
        except (TypeError, ValueError):
            return False

    @staticmethod
    def _password_bytes(password: str) -> bytes:
        if not isinstance(password, str):
            raise UserConfigurationError("A senha deve ser texto.")
        encoded = password.encode("utf-8")
        if len(password) < 12:
            raise UserConfigurationError("A senha deve ter ao menos 12 caracteres.")
        if len(encoded) > 1_024:
            raise UserConfigurationError("A senha excede o tamanho permitido.")
        return encoded

    @staticmethod
    def _encode(value: bytes) -> str:
        return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")

    @staticmethod
    def _decode(value: str) -> bytes:
        return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


class AuthStore:
    """Small SQLite repository created locally when the application starts."""

    def __init__(
        self,
        database_path: str,
        password_hasher: PasswordHasher | None = None,
    ):
        self.database_path = database_path
        self.password_hasher = password_hasher or PasswordHasher()
        self._dummy_password_hash = self.password_hasher.hash(
            secrets.token_urlsafe(32)
        )
        self._prepare_database_directory()
        self._initialize_schema()

    def _prepare_database_directory(self) -> None:
        if self.database_path == ":memory:":
            raise ValueError("Use um arquivo temporário para o banco de demonstração.")
        Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _initialize_schema(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    display_name TEXT NOT NULL,
                    role TEXT NOT NULL CHECK (role IN ('seller', 'admin')),
                    seller_code INTEGER,
                    password_hash TEXT NOT NULL,
                    is_active INTEGER NOT NULL DEFAULT 1
                        CHECK (is_active IN (0, 1)),
                    created_at INTEGER NOT NULL,
                    CHECK (
                        (role = 'seller' AND seller_code IS NOT NULL
                            AND seller_code > 0)
                        OR (role = 'admin' AND seller_code IS NULL)
                    )
                );

                CREATE TABLE IF NOT EXISTS sessions (
                    token_hash TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL
                        REFERENCES users(id) ON DELETE CASCADE,
                    created_at INTEGER NOT NULL,
                    expires_at INTEGER NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_sessions_expires_at
                    ON sessions(expires_at);
                """
            )

    def seed_demo_accounts(self) -> None:
        for account in DEMO_ACCOUNTS:
            if self.username_exists(account.username):
                continue
            try:
                self.create_user(
                    username=account.username,
                    display_name=account.display_name,
                    role=account.role,
                    password=account.password,
                    seller_code=account.seller_code,
                )
            except UserConfigurationError:
                # Another process may have inserted the same public account.
                if not self.username_exists(account.username):
                    raise

    def create_user(
        self,
        *,
        username: str,
        display_name: str,
        role: str,
        password: str,
        seller_code: int | None = None,
    ) -> AuthenticatedUser:
        normalized_username = username.strip().lower()
        normalized_display_name = display_name.strip()
        if not USERNAME_PATTERN.fullmatch(normalized_username):
            raise UserConfigurationError("Nome de usuário inválido.")
        if not normalized_display_name or len(normalized_display_name) > 100:
            raise UserConfigurationError("Nome de exibição inválido.")
        if role == "seller":
            if seller_code is None or seller_code <= 0:
                raise UserConfigurationError(
                    "A conta de vendedor exige uma carteira válida."
                )
        elif role == "admin":
            if seller_code is not None:
                raise UserConfigurationError(
                    "A conta administrativa não pode ter uma carteira."
                )
        else:
            raise UserConfigurationError("Perfil inválido.")

        password_hash = self.password_hasher.hash(password)
        try:
            with self._connect() as connection:
                cursor = connection.execute(
                    """
                    INSERT INTO users (
                        username,
                        display_name,
                        role,
                        seller_code,
                        password_hash,
                        created_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        normalized_username,
                        normalized_display_name,
                        role,
                        seller_code,
                        password_hash,
                        int(time.time()),
                    ),
                )
                user_id = int(cursor.lastrowid)
        except sqlite3.IntegrityError as exc:
            raise UserConfigurationError("Conta já cadastrada.") from exc

        return AuthenticatedUser(
            id=user_id,
            username=normalized_username,
            display_name=normalized_display_name,
            role=role,
            seller_code=seller_code,
        )

    def authenticate(self, username: str, password: str) -> AuthenticatedUser | None:
        normalized_username = username.strip().lower()
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT id, username, display_name, role, seller_code, password_hash
                FROM users
                WHERE username = ? AND is_active = 1
                """,
                (normalized_username,),
            ).fetchone()

        if row is None:
            self.password_hasher.verify(password, self._dummy_password_hash)
            return None
        if not self.password_hasher.verify(password, row["password_hash"]):
            return None
        return self._user_from_row(row)

    def create_session(self, user_id: int, ttl_seconds: int) -> str:
        if ttl_seconds < 1:
            raise ValueError("A duração da sessão deve ser positiva.")
        token = secrets.token_urlsafe(32)
        now = int(time.time())
        with self._connect() as connection:
            connection.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
            connection.execute(
                """
                INSERT INTO sessions (token_hash, user_id, created_at, expires_at)
                VALUES (?, ?, ?, ?)
                """,
                (self._token_hash(token), user_id, now, now + ttl_seconds),
            )
            # Public personas are shared by visitors. Keep a small bounded set so
            # concurrent reviewers do not revoke one another while SQLite remains
            # protected from unbounded session growth.
            connection.execute(
                """
                DELETE FROM sessions
                WHERE token_hash IN (
                    SELECT token_hash
                    FROM sessions
                    WHERE user_id = ?
                    ORDER BY created_at DESC, rowid DESC
                    LIMIT -1 OFFSET ?
                )
                """,
                (user_id, MAX_ACTIVE_SESSIONS_PER_USER),
            )
        return token

    def user_for_session(self, token: str) -> AuthenticatedUser | None:
        if not token:
            return None
        now = int(time.time())
        token_hash = self._token_hash(token)
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT u.id, u.username, u.display_name, u.role, u.seller_code
                FROM sessions AS s
                JOIN users AS u ON u.id = s.user_id
                WHERE s.token_hash = ?
                    AND s.expires_at > ?
                    AND u.is_active = 1
                """,
                (token_hash, now),
            ).fetchone()
            if row is None:
                connection.execute(
                    "DELETE FROM sessions WHERE token_hash = ?", (token_hash,)
                )
                return None
        return self._user_from_row(row)

    def revoke_session(self, token: str) -> None:
        if not token:
            return
        with self._connect() as connection:
            connection.execute(
                "DELETE FROM sessions WHERE token_hash = ?",
                (self._token_hash(token),),
            )

    def username_exists(self, username: str) -> bool:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT 1 FROM users WHERE username = ?",
                (username.strip().lower(),),
            ).fetchone()
        return row is not None

    @staticmethod
    def _token_hash(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    @staticmethod
    def _user_from_row(row: sqlite3.Row) -> AuthenticatedUser:
        seller_code = row["seller_code"]
        return AuthenticatedUser(
            id=int(row["id"]),
            username=str(row["username"]),
            display_name=str(row["display_name"]),
            role=str(row["role"]),
            seller_code=int(seller_code) if seller_code is not None else None,
        )


class AuthService:
    def __init__(
        self,
        store: AuthStore,
        *,
        session_ttl_seconds: int,
        cookie_name: str,
        cookie_secure: bool,
    ):
        self.store = store
        self.session_ttl_seconds = session_ttl_seconds
        self.cookie_name = cookie_name
        self.cookie_secure = cookie_secure

    def login(
        self, username: str, password: str
    ) -> tuple[AuthenticatedUser, str] | None:
        user = self.store.authenticate(username, password)
        if user is None:
            return None
        return user, self.store.create_session(
            user.id, self.session_ttl_seconds
        )

    def current_user(self, token: str | None) -> AuthenticatedUser | None:
        return self.store.user_for_session(token or "")

    def logout(self, token: str | None) -> None:
        self.store.revoke_session(token or "")
