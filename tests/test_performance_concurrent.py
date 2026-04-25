"""
Performance: ramp concurrent requests, record latency and throughput; optional RabbitMQ queue depth.
"""

from __future__ import annotations

import asyncio
import json
import statistics
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app

pytestmark = [pytest.mark.integration, pytest.mark.performance]


def _fetch_rabbit_queue_depth(queue: str) -> int | None:
    """RabbitMQ management API (default user guest). Returns None if unavailable."""
    vhost = urllib.parse.quote("/", safe="")
    name = urllib.parse.quote(queue, safe="")
    url = f"http://127.0.0.1:15672/api/queues/{vhost}/{name}"
    try:
        req = urllib.request.Request(url, headers={})
        password_mgr = urllib.request.HTTPPasswordMgrWithDefaultRealm()
        password_mgr.add_password(None, "http://127.0.0.1:15672", "guest", "guest")
        auth = urllib.request.HTTPBasicAuthHandler(password_mgr)
        opener = urllib.request.build_opener(auth)
        with opener.open(req, timeout=1.0) as resp:  # noqa: S310 — fixed local URL
            data: Any = json.load(resp)
        return int(data.get("messages", 0))
    except (OSError, urllib.error.URLError, ValueError, KeyError):
        return None


async def _one_health_get(client: AsyncClient) -> float:
    t0 = time.perf_counter()
    r = await client.get("/health")
    t1 = time.perf_counter()
    assert r.status_code == 200
    return t1 - t0


@pytest.mark.asyncio
@pytest.mark.parametrize("concurrency", [1, 2, 4, 8])
async def test_increasing_concurrent_health_requests(
    _integration_prereq,
    _truncate_and_seed,
    concurrency: int,
    capsys,
) -> None:
    """
    Staged load against GET /health. Prints summary when run with `pytest -s`.
    """
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test", timeout=30.0) as client:
        per_request_s: list[float] = []
        t_wall0 = time.perf_counter()
        for _ in range(3):
            batch = [asyncio.create_task(_one_health_get(client)) for _ in range(concurrency)]
            per_request_s += await asyncio.gather(*batch)
        wall_s = time.perf_counter() - t_wall0

    total = len(per_request_s)
    throughput = total / wall_s
    p50 = statistics.median(per_request_s) * 1000
    ordered = sorted(per_request_s)
    p99 = (
        ordered[min(int(0.99 * (len(ordered) - 1)), len(ordered) - 1)]
        * 1000
        if ordered
        else 0.0
    )

    depth = _fetch_rabbit_queue_depth("booking.events.worker")

    with capsys.disabled():
        print(
            f"\n[load] concurrency={concurrency} total_requests={total} wall_s={wall_s:.3f} "
            f"throughput_rps={throughput:.1f} p50_ms={p50:.2f} p99_ms={p99:.2f} "
            f"rabbitmq_queue_messages={depth}\n"
        )

    assert p50 < 5_000.0, "sanity: median latency under 5s in-process"
