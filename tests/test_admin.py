from httpx import AsyncClient

from tests.utils import API, PASSWORD, create_admin, create_request, make_provider, register


async def test_admin_endpoints_require_admin(client: AsyncClient) -> None:
    customer = await register(client)
    for path in (
        "/admin/stats",
        "/admin/users",
        "/admin/reports",
        "/admin/inquiries",
        "/admin/logs",
    ):
        r = await client.get(f"{API}{path}", headers=customer["headers"])
        assert r.status_code == 403, path


async def test_stats(client: AsyncClient, session_factory) -> None:
    admin = await create_admin(session_factory)
    provider = await make_provider(client, admin["headers"])
    await make_provider(client, None)
    customer = await register(client)
    await create_request(client, customer, provider, is_emergency=True)

    r = await client.get(f"{API}/admin/stats", headers=admin["headers"])
    assert r.status_code == 200
    stats = r.json()
    assert stats["users_by_role"] == {"customer": 1, "provider": 2, "admin": 1}
    assert stats["requests_by_status"]["pending"] == 1
    assert stats["providers_pending_verification"] == 1
    assert stats["emergency_requests_pending"] == 1


async def test_deactivate_user_blocks_access(client: AsyncClient, session_factory) -> None:
    admin = await create_admin(session_factory)
    customer = await register(client, email="bad@example.com")
    uid = customer["user"]["user_id"]

    r = await client.patch(
        f"{API}/admin/users/{uid}/status", json={"is_active": False}, headers=admin["headers"]
    )
    assert r.status_code == 200 and r.json()["is_active"] is False

    r = await client.get(f"{API}/auth/me", headers=customer["headers"])
    assert r.status_code == 401
    r = await client.post(
        f"{API}/auth/login", json={"email": "bad@example.com", "password": PASSWORD}
    )
    assert r.status_code == 403

    r = await client.patch(
        f"{API}/admin/users/{admin['user_id']}/status",
        json={"is_active": False},
        headers=admin["headers"],
    )
    assert r.status_code == 400

    r = await client.get(
        f"{API}/admin/users", params={"is_active": False}, headers=admin["headers"]
    )
    assert [u["user_id"] for u in r.json()["items"]] == [uid]
    r = await client.get(f"{API}/admin/users", params={"q": "bad@"}, headers=admin["headers"])
    assert r.json()["total"] == 1


async def test_report_moderation_flow(client: AsyncClient, session_factory) -> None:
    admin = await create_admin(session_factory)
    provider = await make_provider(client, admin["headers"])
    other_provider = await make_provider(client, admin["headers"])
    customer = await register(client)
    rid = (await create_request(client, customer, provider)).json()["request_id"]

    r = await client.post(
        f"{API}/reports",
        json={
            "provider_id": other_provider["provider_id"],
            "request_id": rid,
            "reason": "Rude and late",
        },
        headers=customer["headers"],
    )
    assert r.status_code == 422  # request belongs to a different provider

    r = await client.post(
        f"{API}/reports",
        json={"provider_id": provider["provider_id"], "request_id": rid, "reason": "Rude and late"},
        headers=customer["headers"],
    )
    assert r.status_code == 201
    report_id = r.json()["report_id"]
    assert r.json()["status"] == "open"

    r = await client.get(
        f"{API}/admin/reports", params={"status": "open"}, headers=admin["headers"]
    )
    assert [x["report_id"] for x in r.json()["items"]] == [report_id]

    r = await client.patch(
        f"{API}/admin/reports/{report_id}",
        json={"status": "resolved", "resolution_note": "Warned the provider"},
        headers=admin["headers"],
    )
    assert r.status_code == 200
    assert r.json()["handled_by"] == admin["user_id"]

    r = await client.get(f"{API}/reports/mine", headers=customer["headers"])
    assert r.json()["items"][0]["status"] == "resolved"
    r = await client.get(f"{API}/notifications", headers=customer["headers"])
    assert r.json()["items"][0]["type"] == "report.updated"


async def test_inquiry_flow(client: AsyncClient, session_factory) -> None:
    admin = await create_admin(session_factory)
    provider = await register(client, "provider")
    r = await client.post(
        f"{API}/inquiries",
        json={"subject": "Verification", "message": "How long does verification take?"},
        headers=provider["headers"],
    )
    assert r.status_code == 201
    iid = r.json()["inquiry_id"]

    r = await client.patch(f"{API}/admin/inquiries/{iid}", json={}, headers=admin["headers"])
    assert r.status_code == 422
    r = await client.patch(
        f"{API}/admin/inquiries/{iid}",
        json={"status": "resolved", "admin_response": "Usually within 2 working days."},
        headers=admin["headers"],
    )
    assert r.status_code == 200
    r = await client.get(f"{API}/inquiries/mine", headers=provider["headers"])
    item = r.json()["items"][0]
    assert item["status"] == "resolved" and item["admin_response"].startswith("Usually")


async def test_verification_is_logged_and_notified(client: AsyncClient, session_factory) -> None:
    admin = await create_admin(session_factory)
    provider = await make_provider(client, None)
    r = await client.get(
        f"{API}/admin/providers", params={"is_verified": False}, headers=admin["headers"]
    )
    assert [p["provider_id"] for p in r.json()["items"]] == [provider["provider_id"]]

    r = await client.patch(
        f"{API}/admin/providers/{provider['provider_id']}/verification",
        json={"is_verified": True},
        headers=admin["headers"],
    )
    assert r.json()["is_verified"] is True
    r = await client.get(
        f"{API}/admin/logs", params={"target_type": "provider"}, headers=admin["headers"]
    )
    assert r.json()["items"][0]["action"] == "provider.verify"
    r = await client.get(f"{API}/notifications", headers=provider["headers"])
    assert r.json()["items"][0]["type"] == "provider.verification"
