"""Entirely fictional records for the offline portfolio experience."""

from __future__ import annotations

from typing import Any


ROTATING_INVOICED = 1101
ROTATING_SOLD = 1102
ROTATING_RETURNED = 1103
CONTINUOUS_INVOICED = 2101
CONTINUOUS_SOLD = 2102
CONTINUOUS_RETURNED = 2103


SELLERS: tuple[dict[str, str | int], ...] = (
    {"name": "Alex Lima", "code": 7101},
    {"name": "Bianca Reis", "code": 7202},
    {"name": "Caio Prado", "code": 7303},
    {"name": "Dora Monte", "code": 7404},
)


def _items(*quantities: float) -> list[dict[str, float]]:
    return [{"quantity": quantity} for quantity in quantities]


def _transaction(
    transaction_code: int,
    transaction_date: str,
    customer_code: int,
    customer_name: str,
    seller_code: int,
    operation_code: int,
    total_value: float,
    *quantities: float,
) -> dict[str, Any]:
    return {
        "transaction_code": transaction_code,
        "transaction_date": transaction_date,
        "customer_code": customer_code,
        "customer_name": customer_name,
        "seller_code": seller_code,
        "operation_code": operation_code,
        "total_value": total_value,
        "items": _items(*quantities),
    }


# Every identifier, label, date, amount and quantity below was created for this demo.
MOCK_TRANSACTIONS_BY_CUSTOMER: dict[int, tuple[dict[str, Any], ...]] = {
    91_001: (
        # A closed rotating cycle followed by a new open cycle.
        _transaction(
            950_001,
            "2026-05-02T09:00:00",
            91_001,
            "Estúdio Aurora",
            7101,
            ROTATING_INVOICED,
            600.00,
            3,
            2,
        ),
        _transaction(
            950_002,
            "2026-05-09T10:30:00",
            91_001,
            "Estúdio Aurora",
            7101,
            ROTATING_SOLD,
            360.00,
            3,
        ),
        _transaction(
            950_003,
            "2026-05-12T15:00:00",
            91_001,
            "Estúdio Aurora",
            7101,
            ROTATING_RETURNED,
            240.00,
            2,
        ),
        _transaction(
            950_004,
            "2026-08-02T09:20:00",
            91_001,
            "Estúdio Aurora",
            7101,
            ROTATING_INVOICED,
            810.00,
            4,
            2,
        ),
        _transaction(
            950_005,
            "2026-08-10T14:10:00",
            91_001,
            "Estúdio Aurora",
            7101,
            ROTATING_SOLD,
            270.00,
            2,
        ),
    ),
    91_002: (
        # A continuous cycle combines the complete history.
        _transaction(
            951_001,
            "2026-07-15T08:45:00",
            91_002,
            "Loja Horizonte",
            7101,
            CONTINUOUS_INVOICED,
            1_250.00,
            6,
            4,
        ),
        _transaction(
            951_002,
            "2026-07-24T11:00:00",
            91_002,
            "Loja Horizonte",
            7101,
            CONTINUOUS_SOLD,
            500.00,
            4,
        ),
        _transaction(
            951_003,
            "2026-07-27T16:30:00",
            91_002,
            "Loja Horizonte",
            7101,
            CONTINUOUS_RETURNED,
            125.00,
            1,
        ),
    ),
    91_003: (
        _transaction(
            952_001,
            "2026-08-04T10:15:00",
            91_003,
            "Casa Ipê",
            7202,
            ROTATING_INVOICED,
            960.00,
            5,
            3,
        ),
        _transaction(
            952_002,
            "2026-08-08T13:40:00",
            91_003,
            "Casa Ipê",
            7202,
            ROTATING_SOLD,
            360.00,
            3,
        ),
        _transaction(
            952_003,
            "2026-08-11T17:10:00",
            91_003,
            "Casa Ipê",
            7202,
            ROTATING_RETURNED,
            120.00,
            1,
        ),
    ),
    91_004: (
        _transaction(
            953_001,
            "2026-06-01T09:30:00",
            91_004,
            "Vitrine Nuvem",
            7303,
            CONTINUOUS_INVOICED,
            1_440.00,
            7,
            5,
        ),
        _transaction(
            953_002,
            "2026-06-16T12:00:00",
            91_004,
            "Vitrine Nuvem",
            7303,
            CONTINUOUS_SOLD,
            600.00,
            5,
        ),
        _transaction(
            953_003,
            "2026-07-06T08:30:00",
            91_004,
            "Vitrine Nuvem",
            7303,
            CONTINUOUS_INVOICED,
            390.00,
            3,
        ),
        _transaction(
            953_004,
            "2026-07-18T15:45:00",
            91_004,
            "Vitrine Nuvem",
            7303,
            CONTINUOUS_RETURNED,
            240.00,
            2,
        ),
    ),
    91_005: (
        _transaction(
            954_001,
            "2026-08-07T10:05:00",
            91_005,
            "Ateliê Orla",
            7404,
            ROTATING_INVOICED,
            735.00,
            4,
            3,
        ),
        _transaction(
            954_002,
            "2026-08-13T12:35:00",
            91_005,
            "Ateliê Orla",
            7404,
            ROTATING_SOLD,
            210.00,
            2,
        ),
    ),
    91_006: (
        # Fully settled records exercise the positive-pending filter.
        _transaction(
            955_001,
            "2026-07-03T09:10:00",
            91_006,
            "Mercado Jardim",
            7202,
            ROTATING_INVOICED,
            400.00,
            4,
        ),
        _transaction(
            955_002,
            "2026-07-12T14:20:00",
            91_006,
            "Mercado Jardim",
            7202,
            ROTATING_SOLD,
            400.00,
            4,
        ),
    ),
}

