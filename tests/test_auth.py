"""Authentication storage tests using only temporary SQLite files."""

from __future__ import annotations

import hashlib
import sqlite3

from app.auth import (
    AuthStore,
    DEMO_ACCOUNTS,
    MAX_ACTIVE_SESSIONS_PER_USER,
    PasswordHasher,
)


TEST_PASSWORD = "portfolio-test-password-2026"


def store_at(tmp_path) -> AuthStore:
    return AuthStore(
        str(tmp_path / "auth-unit.db"),
        PasswordHasher(iterations=2_000),
    )


def test_password_hasher_uses_salted_pbkdf2_and_verifies_safely():
    hasher = PasswordHasher(iterations=2_000)

    first = hasher.hash(TEST_PASSWORD)
    second = hasher.hash(TEST_PASSWORD)

    assert first.startswith("pbkdf2_sha256$2000$")
    assert TEST_PASSWORD not in first
    assert first != second
    assert hasher.verify(TEST_PASSWORD, first)
    assert not hasher.verify("different-test-password", first)
    assert not hasher.verify(TEST_PASSWORD, "invalid-encoded-value")


def test_session_database_stores_only_a_sha256_token_hash(tmp_path):
    store = store_at(tmp_path)
    user = store.create_user(
        username="seller.test",
        display_name="Rafa Vale (Teste)",
        role="seller",
        seller_code=8_801,
        password=TEST_PASSWORD,
    )

    raw_token = store.create_session(user.id, ttl_seconds=600)
    with sqlite3.connect(store.database_path) as connection:
        stored_token_hash = connection.execute(
            "SELECT token_hash FROM sessions"
        ).fetchone()[0]

    assert stored_token_hash == hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    assert raw_token != stored_token_hash
    assert len(stored_token_hash) == 64
    assert raw_token.encode("utf-8") not in (tmp_path / "auth-unit.db").read_bytes()
    assert store.user_for_session(raw_token) == user

    additional_tokens = [
        store.create_session(user.id, ttl_seconds=600)
        for _ in range(MAX_ACTIVE_SESSIONS_PER_USER)
    ]
    with sqlite3.connect(store.database_path) as connection:
        active_sessions = connection.execute(
            "SELECT COUNT(*) FROM sessions WHERE user_id = ?", (user.id,)
        ).fetchone()[0]

    assert active_sessions == MAX_ACTIVE_SESSIONS_PER_USER
    assert store.user_for_session(raw_token) is None
    assert store.user_for_session(additional_tokens[-1]) == user


def test_public_demo_accounts_seed_idempotently_without_plaintext_passwords(tmp_path):
    store = store_at(tmp_path)

    store.seed_demo_accounts()
    store.seed_demo_accounts()

    with sqlite3.connect(store.database_path) as connection:
        rows = connection.execute(
            """
            SELECT username, role, seller_code, password_hash
            FROM users
            ORDER BY username
            """
        ).fetchall()

    expected = {account.username: account for account in DEMO_ACCOUNTS}
    assert len(rows) == len(expected)
    for username, role, seller_code, password_hash in rows:
        account = expected[username]
        assert role == account.role
        assert seller_code == account.seller_code
        assert password_hash != account.password
        assert store.password_hasher.verify(account.password, password_hash)
        assert store.authenticate(account.username, account.password) is not None
