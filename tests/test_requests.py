from httpx import AsyncClient

from tests.utils import (
    API,
    MATALE,
    category_id,
    create_admin,
    create_request,
    make_provider,
    register,
    town_id,
)


async def _setup(client: AsyncClient, session_factory, **provider_kwargs):  # type: ignore[no-untyped-def]
    admin = await create_admin(session_factory)
    provider = await make_provider(client, admin["headers"], **provider_kwargs)
    customer = await register(client, "customer")
    return admin, provider, customer


async def _notifications(client: AsyncClient, headers: dict[str, str]) -> list[dict]:
    r = await client.get(f"{API}/notifications", headers=headers)
    assert r.status_code == 200
    return r.json()["items"]


async def test_full_request_lifecycle(client: AsyncClient, session_factory) -> None:
    _, provider, customer = await _setup(client, session_factory)

    # UC02: customer sends an emergency request from live GPS
    r = await create_request(client, customer, provider, is_emergency=True)
    assert r.status_code == 201, r.text
    req = r.json()
    rid = req["request_id"]
    assert req["status"] == "pending"
    assert req["location_source"] == "gps"
    assert req["provider_contact"] is None and req["customer_contact"] is None

    # UC03: provider is notified
    notes = await _notifications(client, provider["headers"])
    assert notes[0]["type"] == "request.created"
    assert notes[0]["message"].startswith("EMERGENCY")
    assert notes[0]["request_id"] == rid

    r = await client.get(f"{API}/requests", headers=provider["headers"])
    assert [x["request_id"] for x in r.json()["items"]] == [rid]

    # Cannot complete before accepting
    r = await client.post(f"{API}/requests/{rid}/complete", headers=provider["headers"])
    assert r.status_code == 409

    # UC04: accept -> customer notified, contacts shared
    r = await client.post(f"{API}/requests/{rid}/accept", headers=provider["headers"])
    assert r.status_code == 200
    assert r.json()["status"] == "accepted"
    r = await client.get(f"{API}/requests/{rid}", headers=customer["headers"])
    detail = r.json()
    assert detail["provider_contact"]["phone"] == provider["user"]["phone"]
    assert detail["customer_contact"]["email"] == customer["user"]["email"]
    assert (await _notifications(client, customer["headers"]))[0]["type"] == "request.accepted"

    # Accepting twice is rejected
    r = await client.post(f"{API}/requests/{rid}/accept", headers=provider["headers"])
    assert r.status_code == 409

    # UC07: inspection fee for a multi-day job
    r = await client.post(
        f"{API}/requests/{rid}/inspection-fees",
        json={"amount": 2500, "reason": "Two-day job, travel costs"},
        headers=customer["headers"],
    )
    assert r.status_code == 403
    r = await client.post(
        f"{API}/requests/{rid}/inspection-fees",
        json={"amount": 2500, "reason": "Two-day job, travel costs"},
        headers=provider["headers"],
    )
    assert r.status_code == 201
    assert r.json()["amount"] == 2500 and r.json()["is_multi_day_job"] is True
    r = await client.get(f"{API}/requests/{rid}", headers=customer["headers"])
    assert r.json()["total_inspection_fee"] == 2500
    assert len(r.json()["inspection_fees"]) == 1
    note = (await _notifications(client, customer["headers"]))[0]
    assert note["type"] == "request.inspection_fee_added"
    assert "2,500.00" in note["message"]

    # Complete, then review (UC05)
    r = await client.post(f"{API}/requests/{rid}/complete", headers=provider["headers"])
    assert r.json()["status"] == "completed"
    r = await client.post(
        f"{API}/requests/{rid}/inspection-fees",
        json={"amount": 100, "reason": "Too late"},
        headers=provider["headers"],
    )
    assert r.status_code == 409

    r = await client.post(
        f"{API}/requests/{rid}/review",
        json={"rating": 4, "comment": "Quick and tidy"},
        headers=customer["headers"],
    )
    assert r.status_code == 201
    r = await client.post(
        f"{API}/requests/{rid}/review", json={"rating": 5}, headers=customer["headers"]
    )
    assert r.status_code == 409

    r = await client.get(f"{API}/providers/{provider['provider_id']}")
    assert r.json()["avg_rating"] == 4.0
    assert r.json()["review_count"] == 1
    r = await client.get(f"{API}/providers/{provider['provider_id']}/reviews")
    assert r.json()["items"][0]["customer"]["user_id"] == customer["user"]["user_id"]


async def test_average_rating_over_several_reviews(client: AsyncClient, session_factory) -> None:
    _, provider, _ = await _setup(client, session_factory)
    for rating in (5, 4, 4):
        customer = await register(client)
        rid = (await create_request(client, customer, provider)).json()["request_id"]
        await client.post(f"{API}/requests/{rid}/accept", headers=provider["headers"])
        await client.post(f"{API}/requests/{rid}/complete", headers=provider["headers"])
        r = await client.post(
            f"{API}/requests/{rid}/review", json={"rating": rating}, headers=customer["headers"]
        )
        assert r.status_code == 201
    r = await client.get(f"{API}/providers/{provider['provider_id']}")
    assert r.json()["avg_rating"] == 4.33
    assert r.json()["review_count"] == 3


async def test_reject_with_reason(client: AsyncClient, session_factory) -> None:
    _, provider, customer = await _setup(client, session_factory)
    rid = (await create_request(client, customer, provider)).json()["request_id"]
    r = await client.post(
        f"{API}/requests/{rid}/reject",
        json={"reason": "Fully booked today"},
        headers=provider["headers"],
    )
    assert r.status_code == 200
    assert r.json()["status"] == "rejected"
    assert r.json()["provider_contact"] is None
    note = (await _notifications(client, customer["headers"]))[0]
    assert note["type"] == "request.rejected" and "Fully booked" in note["message"]

    # Rejected requests can no longer be accepted or reviewed
    r = await client.post(f"{API}/requests/{rid}/accept", headers=provider["headers"])
    assert r.status_code == 409
    r = await client.post(
        f"{API}/requests/{rid}/review", json={"rating": 1}, headers=customer["headers"]
    )
    assert r.status_code == 409


async def test_manual_town_request(client: AsyncClient, session_factory) -> None:
    _, provider, customer = await _setup(client, session_factory)
    r = await create_request(
        client, customer, provider, location_source="manual", latitude=None, longitude=None
    )
    assert r.status_code == 422  # town_id missing

    matale = await town_id(client, "Matale")
    r = await create_request(
        client,
        customer,
        provider,
        location_source="manual",
        latitude=None,
        longitude=None,
        town_id=matale,
        address="No. 12, Main Street",
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["town"]["name"] == "Matale"
    assert (body["latitude"], body["longitude"]) == MATALE


async def test_request_validation_against_provider(client: AsyncClient, session_factory) -> None:
    admin, provider, customer = await _setup(client, session_factory)

    r = await create_request(client, customer, provider, fulfillment_mode="shop_visit")
    assert r.status_code == 409  # provider does home visits only

    r = await create_request(
        client, customer, provider, category_id=await category_id(client, "AC Technician")
    )
    assert r.status_code == 409  # provider does not offer that category

    unverified = await make_provider(client, None)
    r = await create_request(client, customer, unverified)
    assert r.status_code == 409

    r = await create_request(client, customer, {"provider_id": 99999})
    assert r.status_code == 404

    r = await create_request(client, customer, provider, latitude=None)
    assert r.status_code == 422  # GPS without coordinates

    # Providers cannot create requests
    r = await create_request(client, provider, provider)
    assert r.status_code == 403


async def test_duplicate_pending_request_blocked(client: AsyncClient, session_factory) -> None:
    _, provider, customer = await _setup(client, session_factory)
    assert (await create_request(client, customer, provider)).status_code == 201
    r = await create_request(client, customer, provider)
    assert r.status_code == 409


async def test_requests_are_private(client: AsyncClient, session_factory) -> None:
    admin, provider, customer = await _setup(client, session_factory)
    other_provider = await make_provider(client, admin["headers"])
    stranger = await register(client)
    rid = (await create_request(client, customer, provider)).json()["request_id"]

    for outsider in (stranger, other_provider):
        r = await client.get(f"{API}/requests/{rid}", headers=outsider["headers"])
        assert r.status_code == 404
    r = await client.post(f"{API}/requests/{rid}/accept", headers=other_provider["headers"])
    assert r.status_code == 404

    r = await client.get(f"{API}/requests", headers=stranger["headers"])
    assert r.json()["total"] == 0

    # Admins see everything, including contacts
    r = await client.get(f"{API}/requests/{rid}", headers=admin["headers"])
    assert r.status_code == 200 and r.json()["customer_contact"] is not None
    r = await client.get(f"{API}/requests", headers=admin["headers"], params={"status": "pending"})
    assert r.json()["total"] == 1


async def test_notification_read_flags(client: AsyncClient, session_factory) -> None:
    _, provider, customer = await _setup(client, session_factory)
    await create_request(client, customer, provider)
    h = provider["headers"]

    r = await client.get(f"{API}/notifications/unread-count", headers=h)
    assert r.json()["unread"] == 2  # verification + new request
    first = (await _notifications(client, h))[0]
    r = await client.post(f"{API}/notifications/{first['notification_id']}/read", headers=h)
    assert r.json()["is_read"] is True
    r = await client.post(
        f"{API}/notifications/{first['notification_id']}/read", headers=customer["headers"]
    )
    assert r.status_code == 404
    await client.post(f"{API}/notifications/read-all", headers=h)
    r = await client.get(f"{API}/notifications/unread-count", headers=h)
    assert r.json()["unread"] == 0
