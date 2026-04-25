"""
Correctness: many users book the same slot; exactly one success; DB has one row for that slot.
"""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import func, select

from tests.conftest import register_user_get_token

pytestmark = pytest.mark.integration


async def _book(client, token: str, slot_id: int) -> int:
    r = await client.post(
        "/api/v1/reservations",
        headers={"Authorization": f"Bearer {token}"},
        json={"slot_id": slot_id},
    )
    return r.status_code


@pytest.mark.asyncio
async def test_concurrent_identical_slot_only_one_201(
    async_client,
    single_available_slot_id: int,
) -> None:
    n = 20
    tokens: list[str] = []
    for i in range(n):
        tokens.append(await register_user_get_token(async_client, i))
    slot_id = single_available_slot_id

    results = await asyncio.gather(
        *(_book(async_client, t, slot_id) for t in tokens),
    )
    assert results.count(201) == 1, f"expected one success, got {results.count(201)}: {results}"
    assert results.count(409) == n - 1, f"expected {n - 1} conflicts: {results}"

    from app.database import SessionLocal
    from app.models import Reservation

    db = SessionLocal()
    try:
        cnt = db.execute(
            select(func.count()).select_from(Reservation).where(Reservation.slot_id == slot_id)
        ).scalar_one()
    finally:
        db.close()
    assert cnt == 1


@pytest.mark.asyncio
async def test_sequential_double_book_fails_409(
    async_client,
    single_available_slot_id: int,
) -> None:
    t1 = await register_user_get_token(async_client, 100)
    t2 = await register_user_get_token(async_client, 101)
    sid = single_available_slot_id
    r1 = await async_client.post(
        "/api/v1/reservations",
        headers={"Authorization": f"Bearer {t1}"},
        json={"slot_id": sid},
    )
    r2 = await async_client.post(
        "/api/v1/reservations",
        headers={"Authorization": f"Bearer {t2}"},
        json={"slot_id": sid},
    )
    assert r1.status_code == 201
    assert r2.status_code == 409
