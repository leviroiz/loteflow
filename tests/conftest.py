"""Shared isolation for the public test suite."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.dependencies import (
    get_auth_service,
    get_consignment_service,
    get_settings,
)
from app.main import app


@pytest.fixture(autouse=True)
def isolated_runtime(monkeypatch: pytest.MonkeyPatch, tmp_path) -> Iterator[None]:
    """Keep every test offline, fast and confined to its temporary directory."""

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("AUTH_DB_PATH", str(tmp_path / "portfolio-test.db"))
    monkeypatch.setenv("AUTH_COOKIE_NAME", "portfolio_test_session")
    monkeypatch.setenv("AUTH_SESSION_TTL_SECONDS", "600")
    monkeypatch.setenv("AUTH_COOKIE_SECURE", "false")
    monkeypatch.setenv("DEMO_SEED_USERS", "true")
    monkeypatch.setenv("MOCK_DELAY_MS", "0")

    app.dependency_overrides.clear()
    get_auth_service.cache_clear()
    get_consignment_service.cache_clear()
    get_settings.cache_clear()
    yield
    app.dependency_overrides.clear()
    get_auth_service.cache_clear()
    get_consignment_service.cache_clear()
    get_settings.cache_clear()


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client
