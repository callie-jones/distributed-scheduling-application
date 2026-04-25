"""
Happy-path coverage for every HTTP route (one linear flow, integration).
"""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.integration


@pytest.mark.asyncio
async def test_happy_path_all_api_routes(async_client) -> None:
    r = await async_client.get("/")
    assert r.status_code == 200
    body = r.json()
    assert body.get("service") == "facility-reservation-api"
    assert body.get("docs") == "/docs"

    r = await async_client.get("/health")
    assert r.status_code == 200
    assert r.json().get("status") == "ok"

    email = "apihappy1@example.com"
    r = await async_client.post(
        "/api/v1/users",
        json={"email": email, "password": "password1234", "full_name": "API Happy Path"},
    )
    assert r.status_code == 201
    created = r.json()
    assert "id" in created
    assert created["email"] == email

    r = await async_client.post(
        "/api/v1/auth/token",
        data={"username": email, "password": "password1234"},
    )
    assert r.status_code == 200
    token = r.json()["access_token"]
    assert r.json().get("token_type") == "bearer"
    auth = {"Authorization": f"Bearer {token}"}

    r = await async_client.get("/api/v1/users/me", headers=auth)
    assert r.status_code == 200
    me = r.json()
    assert me["email"] == email
    assert "id" in me

    r = await async_client.get("/api/v1/facilities")
    assert r.status_code == 200
    facilities = r.json()
    assert isinstance(facilities, list) and len(facilities) >= 1
    facility_id = facilities[0]["id"]

    r = await async_client.get(f"/api/v1/facilities/{facility_id}")
    assert r.status_code == 200
    one_facility = r.json()
    assert one_facility["id"] == facility_id
    assert "name" in one_facility

    r = await async_client.get(f"/api/v1/resources/facility/{facility_id}/list")
    assert r.status_code == 200
    resources = r.json()
    assert isinstance(resources, list) and len(resources) >= 1
    resource_id = resources[0]["id"]

    r = await async_client.get(f"/api/v1/resources/{resource_id}")
    assert r.status_code == 200
    resource = r.json()
    assert resource["id"] == resource_id
    assert resource.get("facility_id") == facility_id
    assert "name" in resource

    r = await async_client.get(
        f"/api/v1/resources/{resource_id}/slots",
        params={"use_cache": "false"},
    )
    assert r.status_code == 200
    slots = r.json()
    assert isinstance(slots, list) and len(slots) >= 1
    slot_id = next((s["id"] for s in slots if s.get("available")), None)
    assert slot_id is not None, "seed data should include at least one open slot"

    r = await async_client.post(
        "/api/v1/reservations",
        headers=auth,
        json={"slot_id": slot_id},
    )
    assert r.status_code == 201
    resv = r.json()
    assert resv["slot_id"] == slot_id
    assert resv.get("user_id") == me["id"]

    r = await async_client.get("/api/v1/reservations/me", headers=auth)
    assert r.status_code == 200
    mine = r.json()
    assert isinstance(mine, list) and len(mine) == 1
    assert mine[0]["id"] == resv["id"]
