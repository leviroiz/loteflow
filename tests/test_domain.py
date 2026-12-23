"""Unit tests for the transport-independent consignment rules."""

from __future__ import annotations

from decimal import Decimal

from app.domain.consignments import calculate_balance


def transaction(
    *,
    code: int,
    occurred_at: str,
    operation: int,
    value: str,
    quantities: tuple[float, ...],
    customer_code: int = 88_001,
    customer_name: str = "Oficina Bromelia",
    seller_code: int = 8_201,
) -> dict:
    return {
        "transaction_code": code,
        "transaction_date": occurred_at,
        "customer_code": customer_code,
        "customer_name": customer_name,
        "seller_code": seller_code,
        "operation_code": operation,
        "total_value": value,
        "items": [{"quantity": quantity} for quantity in quantities],
    }


def test_rotating_lifecycle_keeps_only_the_new_open_cycle():
    events = [
        transaction(
            code=8_800_001,
            occurred_at="2026-01-03T09:00:00",
            operation=1101,
            value="500.00",
            quantities=(3, 2),
        ),
        transaction(
            code=8_800_002,
            occurred_at="2026-01-08T10:00:00",
            operation=1102,
            value="300.00",
            quantities=(3,),
        ),
        transaction(
            code=8_800_003,
            occurred_at="2026-01-10T11:00:00",
            operation=1103,
            value="200.00",
            quantities=(2,),
        ),
        transaction(
            code=8_800_004,
            occurred_at="2026-02-02T12:00:00",
            operation=1101,
            value="400.00",
            quantities=(4,),
            seller_code=8_202,
        ),
        transaction(
            code=8_800_005,
            occurred_at="2026-02-06T13:00:00",
            operation=1102,
            value="100.00",
            quantities=(1,),
            seller_code=8_202,
        ),
    ]

    balance = calculate_balance(reversed(events))

    assert balance is not None
    assert balance.qty_invoiced == 4
    assert balance.qty_sold == 1
    assert balance.qty_returned == 0
    assert balance.qty_pending == 3
    assert balance.pending_value == Decimal("300.00")
    assert balance.last_date == "2026-02-02"
    assert balance.seller_code == 8_202


def test_rotating_cycle_closes_only_when_no_piece_is_left():
    events = [
        transaction(
            code=8_860_001,
            occurred_at="2026-03-02T09:00:00",
            operation=1101,
            value="400.00",
            quantities=(4,),
        ),
        # No piece is left: the cycle closes, even settled for less than shipped.
        transaction(
            code=8_860_002,
            occurred_at="2026-03-06T10:00:00",
            operation=1102,
            value="350.00",
            quantities=(4,),
        ),
        transaction(
            code=8_860_003,
            occurred_at="2026-03-20T11:00:00",
            operation=1101,
            value="300.00",
            quantities=(3,),
        ),
        # One piece is left: the next shipment still belongs to this cycle.
        transaction(
            code=8_860_004,
            occurred_at="2026-03-24T12:00:00",
            operation=1102,
            value="200.00",
            quantities=(2,),
        ),
        transaction(
            code=8_860_005,
            occurred_at="2026-03-27T13:00:00",
            operation=1101,
            value="100.00",
            quantities=(1,),
        ),
    ]

    balance = calculate_balance(events)

    assert balance is not None
    assert balance.pending_value == Decimal("200.00")
    assert balance.qty_pending == 2
    assert balance.qty_invoiced == 4


def test_continuous_lifecycle_aggregates_closed_and_open_history():
    events = [
        transaction(
            code=8_810_001,
            occurred_at="2026-03-01T09:00:00",
            operation=2101,
            value="500.00",
            quantities=(5,),
        ),
        transaction(
            code=8_810_002,
            occurred_at="2026-03-05T09:00:00",
            operation=2102,
            value="500.00",
            quantities=(5,),
        ),
        transaction(
            code=8_810_003,
            occurred_at="2026-04-01T09:00:00",
            operation=2101,
            value="300.00",
            quantities=(3,),
            seller_code=8_203,
        ),
        transaction(
            code=8_810_004,
            occurred_at="2026-04-04T09:00:00",
            operation=2103,
            value="100.00",
            quantities=(1,),
            seller_code=8_203,
        ),
    ]

    balance = calculate_balance(events)

    assert balance is not None
    assert balance.qty_invoiced == 8
    assert balance.qty_sold == 5
    assert balance.qty_returned == 1
    assert balance.qty_pending == 2
    assert balance.pending_value == Decimal("200.00")
    assert balance.last_date == "2026-04-01"
    assert balance.seller_code == 8_203


def test_money_is_rounded_half_up_per_event():
    events = [
        transaction(
            code=8_820_001,
            occurred_at="2026-05-01T08:00:00",
            operation=2101,
            value="10.005",
            quantities=(2,),
        ),
        transaction(
            code=8_820_002,
            occurred_at="2026-05-02T08:00:00",
            operation=2102,
            value="3.335",
            quantities=(1,),
        ),
    ]

    balance = calculate_balance(events)

    assert balance is not None
    assert balance.invoiced_value == Decimal("10.01")
    assert balance.sold_value == Decimal("3.34")
    assert balance.pending_value == Decimal("6.67")


def test_irrelevant_events_do_not_change_a_relevant_balance():
    relevant = transaction(
        code=8_830_001,
        occurred_at="2026-06-01T08:00:00",
        operation=1101,
        value="90.00",
        quantities=(2, 1),
    )
    irrelevant = transaction(
        code=8_830_002,
        occurred_at="2026-06-02T08:00:00",
        operation=9909,
        value="9999.99",
        quantities=(999,),
    )

    balance = calculate_balance([irrelevant, relevant])

    assert balance is not None
    assert balance.qty_invoiced == 3
    assert balance.qty_pending == 3
    assert balance.pending_value == Decimal("90.00")
    assert calculate_balance([irrelevant]) is None


def test_mixed_timezone_forms_select_the_latest_outbound_safely():
    events = [
        transaction(
            code=8_840_001,
            occurred_at="2026-07-01T09:00:00",
            operation=2101,
            value="100.00",
            quantities=(1,),
            seller_code=8_204,
        ),
        transaction(
            code=8_840_002,
            occurred_at="2026-07-02T09:00:00Z",
            operation=2101,
            value="200.00",
            quantities=(2,),
            seller_code=8_205,
        ),
    ]

    balance = calculate_balance(events)

    assert balance is not None
    assert balance.last_date == "2026-07-02"
    assert balance.seller_code == 8_205


def test_rotating_cycle_orders_offset_timestamps_chronologically():
    events = [
        transaction(
            code=8_850_001,
            occurred_at="2026-07-02T00:30:00+02:00",
            operation=1101,
            value="100.00",
            quantities=(1,),
            seller_code=8_206,
        ),
        transaction(
            code=8_850_002,
            occurred_at="2026-07-01T23:00:00Z",
            operation=1102,
            value="100.00",
            quantities=(1,),
            seller_code=8_206,
        ),
        transaction(
            code=8_850_003,
            occurred_at="2026-07-02T00:00:00Z",
            operation=1101,
            value="200.00",
            quantities=(2,),
            seller_code=8_207,
        ),
    ]

    balance = calculate_balance(events)

    assert balance is not None
    assert balance.qty_invoiced == 2
    assert balance.qty_sold == 0
    assert balance.qty_pending == 2
    assert balance.pending_value == Decimal("200.00")
    assert balance.last_date == "2026-07-02"
    assert balance.seller_code == 8_207
