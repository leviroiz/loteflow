"""Offline consignment dashboards backed only by synthetic records."""

from __future__ import annotations

import asyncio
from enum import Enum
from typing import Any

from app.config import Settings
from app.data.mock_data import MOCK_TRANSACTIONS_BY_CUSTOMER, SELLERS
from app.domain.consignments import calculate_balance


DEMO_PERIOD = {"start": "2026-05-01", "end": "2026-08-15"}


class DemoScenario(str, Enum):
    DATA = "data"
    EMPTY = "empty"
    ERROR = "error"


class DemoScenarioError(RuntimeError):
    """Signals the intentional, sanitized error state of the demo."""


class SellerNotFoundError(LookupError):
    """Raised when a synthetic seller code does not exist."""


class ConsignmentService:
    def __init__(self, settings: Settings):
        self.settings = settings

    def sellers(self) -> list[dict[str, str | int]]:
        return [dict(seller) for seller in SELLERS]

    def seller_by_code(self, seller_code: int) -> dict[str, str | int]:
        seller = next(
            (item for item in SELLERS if item["code"] == seller_code), None
        )
        if seller is None:
            raise SellerNotFoundError
        return dict(seller)

    async def seller_dashboard(
        self,
        seller_code: int,
        *,
        scenario: DemoScenario | str = DemoScenario.DATA,
        delay_ms: int | None = None,
    ) -> dict[str, Any]:
        normalized_scenario = await self._prepare_scenario(scenario, delay_ms)
        seller = self.seller_by_code(seller_code)
        rows = (
            self._pending_rows(seller_codes={seller_code})
            if normalized_scenario is DemoScenario.DATA
            else []
        )
        return {
            "seller": seller,
            "source": "synthetic_demo",
            "scenario": normalized_scenario.value,
            "period": dict(DEMO_PERIOD),
            "summary": self._summary(rows),
            "items": rows,
        }

    async def admin_dashboard(
        self,
        *,
        scenario: DemoScenario | str = DemoScenario.DATA,
        delay_ms: int | None = None,
    ) -> dict[str, Any]:
        normalized_scenario = await self._prepare_scenario(scenario, delay_ms)
        rows = (
            self._pending_rows(
                seller_codes={int(seller["code"]) for seller in SELLERS}
            )
            if normalized_scenario is DemoScenario.DATA
            else []
        )

        seller_summaries = []
        for seller in SELLERS:
            seller_rows = [
                row for row in rows if row["seller_code"] == seller["code"]
            ]
            seller_summaries.append(
                {
                    "code": seller["code"],
                    "name": seller["name"],
                    **self._summary(seller_rows),
                }
            )

        summary = self._summary(rows)
        summary["sellers"] = sum(
            item["clients"] > 0 for item in seller_summaries
        )
        return {
            "mode": "admin",
            "source": "synthetic_demo",
            "scenario": normalized_scenario.value,
            "period": dict(DEMO_PERIOD),
            "summary": summary,
            "sellers": seller_summaries,
            "items": rows,
        }

    async def _prepare_scenario(
        self,
        scenario: DemoScenario | str,
        delay_ms: int | None,
    ) -> DemoScenario:
        try:
            normalized = (
                scenario
                if isinstance(scenario, DemoScenario)
                else DemoScenario(str(scenario))
            )
        except ValueError as exc:
            raise ValueError("Cenário de demonstração inválido.") from exc

        selected_delay = (
            self.settings.mock_delay_ms if delay_ms is None else delay_ms
        )
        selected_delay = min(
            max(int(selected_delay), 0), self.settings.mock_max_delay_ms
        )
        if selected_delay:
            await asyncio.sleep(selected_delay / 1_000)

        if normalized is DemoScenario.ERROR:
            raise DemoScenarioError
        return normalized

    def _pending_rows(self, seller_codes: set[int]) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for transactions in MOCK_TRANSACTIONS_BY_CUSTOMER.values():
            balance = calculate_balance(transactions)
            if (
                balance is None
                or balance.seller_code not in seller_codes
                or balance.qty_pending <= 0
            ):
                continue
            row = balance.to_dict()
            seller = self.seller_by_code(int(balance.seller_code))
            row["seller_name"] = seller["name"]
            rows.append(row)

        rows.sort(
            key=lambda row: (row["last_date"] or "", row["customer_name"]),
            reverse=True,
        )
        return rows

    @staticmethod
    def _summary(rows: list[dict[str, Any]]) -> dict[str, int | float]:
        return {
            "clients": len(rows),
            "qty_pending": round(
                sum(float(row["qty_pending"]) for row in rows), 3
            ),
            "pending_value": round(
                sum(float(row["pending_value"]) for row in rows), 2
            ),
        }

