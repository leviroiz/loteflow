"""Consignment balance rules independent from transport and persistence."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Iterable


# These codes are fictional and exist only to demonstrate two lifecycle strategies.
OPERATION_RULES: dict[int, tuple[str, str]] = {
    1101: ("rotating", "invoiced"),
    1102: ("rotating", "sold"),
    1103: ("rotating", "returned"),
    2101: ("continuous", "invoiced"),
    2102: ("continuous", "sold"),
    2103: ("continuous", "returned"),
}

_ZERO = Decimal("0.00")
_CENT = Decimal("0.01")


@dataclass(frozen=True, slots=True)
class ConsignmentBalance:
    customer_code: int
    customer_name: str
    seller_code: int | None
    last_date: str | None
    qty_invoiced: float
    qty_sold: float
    qty_returned: float
    qty_pending: float
    invoiced_value: Decimal
    sold_value: Decimal
    returned_value: Decimal
    pending_value: Decimal

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        for field_name in (
            "invoiced_value",
            "sold_value",
            "returned_value",
            "pending_value",
        ):
            payload[field_name] = float(payload[field_name])
        return payload


def _money(value: Any) -> Decimal:
    return Decimal(str(value or 0)).quantize(_CENT, rounding=ROUND_HALF_UP)


def transaction_quantity(transaction: dict[str, Any]) -> float:
    """Return the sum of item quantities for one transaction."""

    return sum(
        float(item.get("quantity") or 0)
        for item in (transaction.get("items") or [])
    )


def _transaction_code_for_sort(transaction: dict[str, Any], fallback: int) -> int:
    try:
        return int(transaction.get("transaction_code"))
    except (TypeError, ValueError):
        return fallback


def _current_rotating_cycle(
    relevant: list[tuple[dict[str, Any], int]],
) -> list[tuple[dict[str, Any], int]]:
    """Keep only the current cycle, or the most recently closed one.

    A rotating lifecycle starts over after quantity and value both reach zero.
    A continuous lifecycle is deliberately aggregated in full by ``calculate_balance``.
    """

    indexed = [
        (transaction, operation, index)
        for index, (transaction, operation) in enumerate(relevant)
    ]
    indexed.sort(
        key=lambda entry: (
            _parse_datetime(entry[0].get("transaction_date")) or datetime.min,
            _transaction_code_for_sort(entry[0], entry[2]),
            entry[2],
        )
    )

    closed_cycles: list[list[tuple[dict[str, Any], int]]] = []
    current_cycle: list[tuple[dict[str, Any], int]] = []
    pending_quantity = 0.0
    pending_value = _ZERO

    for transaction, operation, _ in indexed:
        _, bucket = OPERATION_RULES[operation]
        direction = 1 if bucket == "invoiced" else -1
        pending_quantity += direction * transaction_quantity(transaction)
        pending_value += direction * _money(transaction.get("total_value"))
        current_cycle.append((transaction, operation))

        if (
            round(pending_quantity, 3) == 0
            and pending_value.quantize(_CENT, rounding=ROUND_HALF_UP) == _ZERO
        ):
            closed_cycles.append(current_cycle)
            current_cycle = []
            pending_quantity = 0.0
            pending_value = _ZERO

    if current_cycle:
        return current_cycle
    return closed_cycles[-1] if closed_cycles else []


def _parse_datetime(raw_value: Any) -> datetime | None:
    if not raw_value:
        return None
    try:
        parsed = datetime.fromisoformat(str(raw_value).replace("Z", "+00:00"))
        if parsed.tzinfo is not None:
            return parsed.astimezone(timezone.utc).replace(tzinfo=None)
        return parsed
    except ValueError:
        return None


def calculate_balance(
    transactions: Iterable[dict[str, Any]],
) -> ConsignmentBalance | None:
    """Aggregate sent, sold, returned and pending quantities and values."""

    relevant: list[tuple[dict[str, Any], int]] = []
    for transaction in transactions:
        try:
            operation = int(transaction.get("operation_code"))
        except (TypeError, ValueError):
            continue
        if operation in OPERATION_RULES:
            relevant.append((transaction, operation))

    if not relevant:
        return None

    families = {OPERATION_RULES[operation][0] for _, operation in relevant}
    if families == {"rotating"}:
        relevant = _current_rotating_cycle(relevant)
    if not relevant:
        return None

    first_transaction = relevant[0][0]
    customer_code = int(first_transaction.get("customer_code") or 0)
    customer_name = str(first_transaction.get("customer_name") or "")

    quantities = {"invoiced": 0.0, "sold": 0.0, "returned": 0.0}
    values = {"invoiced": _ZERO, "sold": _ZERO, "returned": _ZERO}
    latest_outbound: dict[str, Any] | None = None
    latest_outbound_at: datetime | None = None

    for transaction, operation in relevant:
        _, bucket = OPERATION_RULES[operation]
        quantities[bucket] += transaction_quantity(transaction)
        values[bucket] += _money(transaction.get("total_value"))

        if bucket == "invoiced":
            transaction_at = _parse_datetime(transaction.get("transaction_date"))
            if transaction_at and (
                latest_outbound_at is None or transaction_at > latest_outbound_at
            ):
                latest_outbound_at = transaction_at
                latest_outbound = transaction

    pending_quantity = round(
        quantities["invoiced"]
        - quantities["sold"]
        - quantities["returned"],
        3,
    )
    pending_value = (
        values["invoiced"] - values["sold"] - values["returned"]
    ).quantize(_CENT, rounding=ROUND_HALF_UP)

    seller_code = None
    if latest_outbound and latest_outbound.get("seller_code") is not None:
        seller_code = int(latest_outbound["seller_code"])

    return ConsignmentBalance(
        customer_code=customer_code,
        customer_name=customer_name,
        seller_code=seller_code,
        last_date=latest_outbound_at.date().isoformat()
        if latest_outbound_at
        else None,
        qty_invoiced=round(quantities["invoiced"], 3),
        qty_sold=round(quantities["sold"], 3),
        qty_returned=round(quantities["returned"], 3),
        qty_pending=pending_quantity,
        invoiced_value=values["invoiced"].quantize(_CENT),
        sold_value=values["sold"].quantize(_CENT),
        returned_value=values["returned"].quantize(_CENT),
        pending_value=pending_value,
    )
