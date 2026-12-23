"""Contract tests for the offline dashboard service."""

from __future__ import annotations

import asyncio

import pytest

from app.config import Settings
from app.data.mock_data import SELLERS
from app.services.consignments import (
    ConsignmentService,
    DemoScenario,
    DemoScenarioError,
    SellerNotFoundError,
)


def service() -> ConsignmentService:
    return ConsignmentService(Settings(mock_delay_ms=0))


def test_seller_data_scenario_returns_only_positive_rows_from_its_wallet():
    selected = SELLERS[0]

    payload = asyncio.run(
        service().seller_dashboard(int(selected["code"]), scenario=DemoScenario.DATA)
    )

    assert payload["source"] == "synthetic_demo"
    assert payload["scenario"] == "data"
    assert payload["seller"] == selected
    assert payload["items"]
    assert all(row["seller_code"] == selected["code"] for row in payload["items"])
    assert all(row["qty_pending"] > 0 for row in payload["items"])
    assert payload["summary"]["clients"] == len(payload["items"])
    assert payload["summary"]["qty_pending"] == round(
        sum(row["qty_pending"] for row in payload["items"]), 3
    )
    assert payload["summary"]["pending_value"] == round(
        sum(row["pending_value"] for row in payload["items"]), 2
    )


def test_admin_data_scenario_consolidates_all_demo_wallets():
    payload = asyncio.run(service().admin_dashboard(scenario="data"))
    known_codes = {seller["code"] for seller in SELLERS}

    assert payload["mode"] == "admin"
    assert payload["source"] == "synthetic_demo"
    assert payload["items"]
    assert {row["seller_code"] for row in payload["items"]} <= known_codes
    assert {summary["code"] for summary in payload["sellers"]} == known_codes
    assert payload["summary"]["clients"] == len(payload["items"])
    assert payload["summary"]["sellers"] == sum(
        summary["clients"] > 0 for summary in payload["sellers"]
    )


def test_dashboard_lists_only_customers_who_still_have_pieces(
    monkeypatch: pytest.MonkeyPatch,
):
    def event(customer: int, day: int, operation: int, value: str, pieces: int) -> dict:
        return {
            "transaction_code": 8_900_000 + day,
            "transaction_date": f"2026-08-{day:02d}T09:00:00",
            "customer_code": customer,
            "customer_name": f"Cliente {customer}",
            "seller_code": SELLERS[0]["code"],
            "operation_code": operation,
            "total_value": value,
            "items": [{"quantity": pieces}],
        }

    monkeypatch.setattr(
        "app.services.consignments.MOCK_TRANSACTIONS_BY_CUSTOMER",
        {
            # Every piece was settled, for less than the shipped value.
            89_001: (
                event(89_001, 1, 1101, "400.00", 4),
                event(89_001, 5, 1102, "350.00", 4),
            ),
            89_002: (event(89_002, 3, 1101, "100.00", 1),),
        },
    )

    payload = asyncio.run(service().admin_dashboard())

    assert [row["customer_code"] for row in payload["items"]] == [89_002]
    assert payload["summary"]["clients"] == 1
    assert payload["summary"]["pending_value"] == 100


@pytest.mark.parametrize("dashboard", ["seller", "admin"])
def test_empty_scenario_has_a_stable_zero_summary(dashboard: str):
    dashboard_service = service()
    if dashboard == "seller":
        payload = asyncio.run(
            dashboard_service.seller_dashboard(
                int(SELLERS[1]["code"]), scenario=DemoScenario.EMPTY
            )
        )
    else:
        payload = asyncio.run(
            dashboard_service.admin_dashboard(scenario=DemoScenario.EMPTY)
        )

    assert payload["scenario"] == "empty"
    assert payload["items"] == []
    assert payload["summary"]["clients"] == 0
    assert payload["summary"]["qty_pending"] == 0
    assert payload["summary"]["pending_value"] == 0


@pytest.mark.parametrize("dashboard", ["seller", "admin"])
def test_error_scenario_raises_only_the_sanitized_demo_exception(dashboard: str):
    dashboard_service = service()

    with pytest.raises(DemoScenarioError):
        if dashboard == "seller":
            asyncio.run(
                dashboard_service.seller_dashboard(
                    int(SELLERS[2]["code"]), scenario="error"
                )
            )
        else:
            asyncio.run(dashboard_service.admin_dashboard(scenario="error"))


def test_unknown_seller_is_rejected():
    with pytest.raises(SellerNotFoundError):
        asyncio.run(service().seller_dashboard(89_999, scenario="data"))
