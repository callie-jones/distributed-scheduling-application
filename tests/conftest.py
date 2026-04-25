"""
Integration tests expect services reachable from the host (e.g. after `docker compose up`).

- Postgres: DATABASE_URL (default app:app@localhost:5432/reservations)
- Redis: TEST_REDIS_URL or redis://localhost:6379/15 to avoid clobbering dev data on :6379/0
- Rabbit failure tests: optional; management API for queue depth uses port 15672
"""

from __future__ import annotations

import os
import socket
from collections.abc import AsyncIterator
from typing import TYPE_CHECKING

import pytest

# Configure env before any `app` import (so engine + Redis use test URLs).
if not os.environ.get("PYTEST_SKIP_ENV_MANGLE"):
    os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://app:app@localhost:5432/reservations")
    os.environ["REDIS_URL"] = os.environ.get("TEST_REDIS_URL", "redis://localhost:6379/15")
    os.environ.setdefault("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/")
    os.environ.setdefault("JWT_SECRET", "test-secret-for-pytest-only")


def _host_port_reachable(host: str, port: int, timeout: float = 1.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def require_service(host: str, port: int, name: str) -> None:
    if not _host_port_reachable(host, port):
        pytest.skip(f"{name} not reachable at {host}:{port} (start docker compose?)")


@pytest.fixture
def _integration_prereq() -> None:
    require_service("127.0.0.1", 5432, "PostgreSQL")
    require_service("127.0.0.1", 6379, "Redis")


@pytest.fixture
def _truncate_and_seed() -> None:
    from sqlalchemy import text

    from app.database import Base, SessionLocal, engine
    from app.seed import seed_if_empty

    Base.metadata.create_all(bind=engine)
    with engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE TABLE reservations, slots, resources, facilities, users "
                "RESTART IDENTITY CASCADE"
            )
        )
    db = SessionLocal()
    try:
        seed_if_empty(db)
    finally:
        db.close()
    r = _flush_redis_test_db()
    if r is not None:
        r.close()


def _flush_redis_test_db():
    from redis import Redis

    url = os.environ.get("REDIS_URL", "redis://localhost:6379/15")
    r = Redis.from_url(url, decode_responses=True)
    try:
        r.ping()
    except Exception:
        return None
    r.flushdb()
    return r


@pytest.fixture
async def async_client(_integration_prereq, _truncate_and_seed) -> AsyncIterator:
    from httpx import ASGITransport, AsyncClient

    from app.main import app

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test", timeout=60.0) as client:
        yield client


async def register_user_get_token(client, index: int) -> str:
    email = f"user{index}@example.com"
    r = await client.post(
        "/api/v1/users",
        json={"email": email, "password": "password1234", "full_name": f"U{index}"},
    )
    assert r.status_code == 201, r.text
    r = await client.post(
        "/api/v1/auth/token",
        data={"username": email, "password": "password1234"},
    )
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


@pytest.fixture
async def single_available_slot_id(async_client) -> int:
    r = await async_client.get("/api/v1/facilities")
    assert r.status_code == 200
    facilities = r.json()
    assert facilities
    facility_id = facilities[0]["id"]
    r = await async_client.get(f"/api/v1/resources/facility/{facility_id}/list")
    assert r.status_code == 200
    resources = r.json()
    assert resources
    resource_id = resources[0]["id"]
    r = await async_client.get(
        f"/api/v1/resources/{resource_id}/slots", params={"use_cache": "false"}
    )
    assert r.status_code == 200
    slots = r.json()
    for s in slots:
        if s.get("available"):
            return s["id"]
    raise RuntimeError("No available slot in seed data")


if TYPE_CHECKING:
    pass
