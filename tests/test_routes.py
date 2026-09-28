"""FastAPI route, RBAC, template and static-asset tests."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.auth import DEMO_ACCOUNTS, DemoAccount, public_demo_accounts
from app.data.mock_data import SELLERS
from app.dependencies import (
    get_auth_service,
    get_consignment_service,
    get_settings,
)
from app.main import app


def account_for(role: str) -> DemoAccount:
    return next(account for account in DEMO_ACCOUNTS if account.role == role)


def opening_tag(html: str, element_id: str) -> str:
    marker = f'id="{element_id}"'
    marker_at = html.index(marker)
    start = html.rfind("<", 0, marker_at)
    end = html.index(">", marker_at)
    return html[start : end + 1]


def login(client: TestClient, role: str) -> tuple[DemoAccount, object]:
    account = account_for(role)
    response = client.post(
        "/api/auth/login",
        json={"username": account.username, "password": account.password},
    )
    assert response.status_code == 200
    return account, response


def test_public_status_login_template_and_assets(client: TestClient):
    redirect = client.get("/", follow_redirects=False)
    login_page = client.get("/login")
    health = client.get("/health")
    status = client.get("/api/status")
    accounts = client.get("/api/auth/demo-accounts")
    docs = client.get("/docs")
    schema = client.get("/openapi.json")

    assert redirect.status_code == 303
    assert redirect.headers["location"] == "/login"
    assert login_page.status_code == 200
    assert 'id="loginForm"' in login_page.text
    for account in DEMO_ACCOUNTS:
        assert f'data-demo-username="{account.username}"' in login_page.text
    assert health.json() == {"status": "ok"}
    assert status.status_code == 200
    assert status.json()["mode"] == "demo"
    assert status.json()["data_source"] == "synthetic"
    assert accounts.json()["accounts"] == public_demo_accounts()
    assert docs.status_code == 404
    assert schema.status_code == 404

    for path in (
        "/static/brand/mark.svg",
        "/static/css/base.css",
        "/static/css/dashboard.css",
        "/static/js/dashboard.js",
    ):
        asset = client.get(path)
        assert asset.status_code == 200
        assert asset.content

    assert "image/svg+xml" in client.get("/static/brand/mark.svg").headers[
        "content-type"
    ]
    assert "text/css" in client.get("/static/css/base.css").headers["content-type"]
    assert login_page.headers["cache-control"] == "no-store"
    assert login_page.headers["x-frame-options"] == "DENY"
    assert login_page.headers["content-security-policy"].startswith(
        "default-src 'self'"
    )


def test_login_cookie_me_logout_and_server_side_revocation(client: TestClient):
    invalid = client.post(
        "/api/auth/login",
        json={
            "username": account_for("seller").username,
            "password": "invalid-test-password",
        },
    )
    assert invalid.status_code == 401
    assert invalid.json()["error"]["code"] == "invalid_credentials"

    account, response = login(client, "seller")
    expected_user = {
        "username": account.username,
        "display_name": account.display_name,
        "role": account.role,
        "seller_code": account.seller_code,
    }
    assert response.json()["user"] == expected_user
    cookie_header = response.headers["set-cookie"].lower()
    assert "httponly" in cookie_header
    assert "samesite=strict" in cookie_header
    assert "path=/" in cookie_header

    token = client.cookies.get(get_settings().auth_cookie_name)
    assert token
    assert client.get("/api/auth/me").json() == {"user": expected_user}

    logout = client.post("/api/auth/logout")
    assert logout.status_code == 200
    assert logout.json() == {"ok": True}
    client.cookies.set(get_settings().auth_cookie_name, token)
    replay = client.get("/api/auth/me")
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "authentication_required"


def test_seller_is_confined_to_its_own_wallet(client: TestClient):
    account, _ = login(client, "seller")
    own_seller = next(
        seller for seller in SELLERS if seller["code"] == account.seller_code
    )
    other_seller = next(
        seller for seller in SELLERS if seller["code"] != account.seller_code
    )

    sellers = client.get("/api/sellers")
    own_wallet = client.get("/api/consignments")
    blocked_wallet = client.get(
        "/api/consignments", params={"seller": other_seller["code"]}
    )
    blocked_admin = client.get("/api/admin/consignments")
    dashboard = client.get("/")

    assert sellers.json() == [own_seller]
    assert own_wallet.status_code == 200
    assert own_wallet.json()["seller"]["code"] == account.seller_code
    assert all(
        row["seller_code"] == account.seller_code
        for row in own_wallet.json()["items"]
    )
    assert blocked_wallet.status_code == 403
    assert blocked_wallet.json()["error"]["code"] == "seller_scope_denied"
    assert blocked_admin.status_code == 403
    assert blocked_admin.json()["error"]["code"] == "admin_required"
    assert dashboard.status_code == 200
    assert 'data-user-role="seller"' in dashboard.text
    assert f'data-seller-code="{account.seller_code}"' in dashboard.text
    assert 'id="loadingState"' in dashboard.text
    assert 'id="emptyState"' in dashboard.text
    assert 'id="errorState"' in dashboard.text
    assert 'class="mode-switcher"' not in dashboard.text
    assert " hidden" in opening_tag(dashboard.text, "sellerMetric")
    assert " hidden" in opening_tag(dashboard.text, "sellerHeader")


def test_admin_can_select_wallet_and_open_consolidated_scenarios(client: TestClient):
    login(client, "admin")
    selected_seller = SELLERS[-1]

    sellers = client.get("/api/sellers")
    missing_seller = client.get("/api/consignments")
    selected_wallet = client.get(
        "/api/consignments", params={"seller": selected_seller["code"]}
    )
    consolidated = client.get("/api/admin/consignments")
    empty = client.get(
        "/api/admin/consignments", params={"scenario": "empty"}
    )
    failure = client.get(
        "/api/admin/consignments", params={"scenario": "error"}
    )
    dashboard = client.get("/")

    assert sellers.status_code == 200
    assert {item["code"]: item["name"] for item in sellers.json()} == {
        item["code"]: item["name"] for item in SELLERS
    }
    assert missing_seller.status_code == 422
    assert missing_seller.json()["error"]["code"] == "seller_required"
    assert selected_wallet.status_code == 200
    assert selected_wallet.json()["seller"] == selected_seller
    assert consolidated.status_code == 200
    assert consolidated.json()["mode"] == "admin"
    assert consolidated.json()["scenario"] == "data"
    assert empty.status_code == 200
    assert empty.json()["items"] == []
    assert empty.json()["summary"]["clients"] == 0
    assert failure.status_code == 503
    assert failure.json()["error"]["code"] == "demo_unavailable"
    assert dashboard.status_code == 200
    assert 'data-user-role="admin"' in dashboard.text
    assert 'data-mode="admin"' in dashboard.text
    assert 'class="mode-switcher"' in dashboard.text
    assert " hidden" not in opening_tag(dashboard.text, "sellerMetric")


def test_disabled_demo_seed_hides_public_personas(
    monkeypatch: pytest.MonkeyPatch, tmp_path
):
    monkeypatch.setenv("DEMO_SEED_USERS", "false")
    monkeypatch.setenv("AUTH_DB_PATH", str(tmp_path / "seed-disabled.db"))
    get_auth_service.cache_clear()
    get_settings.cache_clear()

    with TestClient(app) as disabled_client:
        login_page = disabled_client.get("/login")
        accounts = disabled_client.get("/api/auth/demo-accounts").json()

    assert login_page.status_code == 200
    assert "data-demo-username" not in login_page.text
    assert "Credenciais públicas:" not in login_page.text
    assert accounts["accounts"] == []
    assert accounts["notice"] == (
        "Personas de demonstração desativadas neste ambiente."
    )
    assert all(
        not get_auth_service().store.username_exists(account.username)
        for account in DEMO_ACCOUNTS
    )


def test_unexpected_api_error_keeps_sanitized_body_and_security_headers():
    def broken_service():
        raise RuntimeError("controlled test failure")

    with TestClient(app, raise_server_exceptions=False) as failing_client:
        login(failing_client, "admin")
        app.dependency_overrides[get_consignment_service] = broken_service
        try:
            response = failing_client.get("/api/admin/consignments")
        finally:
            app.dependency_overrides.pop(get_consignment_service, None)

    assert response.status_code == 500
    assert response.json() == {
        "error": {
            "code": "internal_error",
            "message": "Ocorreu um erro inesperado. Tente novamente.",
        }
    }
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["content-security-policy"].startswith(
        "default-src 'self'"
    )
