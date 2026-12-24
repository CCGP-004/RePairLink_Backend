from httpx import AsyncClient

from app.core.config import settings
from tests.utils import (
    API,
    COLOMBO,
    KANDY,
    MATALE,
    NEAR_MATALE,
    category_id,
    create_admin,
    make_provider,
    register,
    town_id,
)


async def test_provider_profile_requires_location(client: AsyncClient) -> None:
    account = await register(client, "provider")
    r = await client.put(
        f"{API}/providers/me",
        json={"business_name": "No Location", "supports_home_visit": True},
        headers=account["headers"],
    )
    assert r.status_code == 422


async def test_provider_profile_uses_town_centre_when_no_gps(client: AsyncClient) -> None:
    account = await register(client, "provider")
    r = await client.put(
        f"{API}/providers/me",
        json={"business_name": "Town Repairs", "town_id": await town_id(client, "Kandy")},
        headers=account["headers"],
    )
    assert r.status_code == 201
    body = r.json()
    assert (body["latitude"], body["longitude"]) == KANDY
    assert body["town"]["name"] == "Kandy"
    assert body["is_verified"] is False

    # Second PUT updates instead of creating
    r = await client.put(
        f"{API}/providers/me",
        json={
            "business_name": "Town Repairs Ltd",
            "provider_type": "company",
            "town_id": body["town"]["town_id"],
        },
        headers=account["headers"],
    )
    assert r.status_code == 200
    assert r.json()["provider_id"] == body["provider_id"]
    assert r.json()["provider_type"] == "company"


async def test_customer_cannot_create_provider_profile(client: AsyncClient) -> None:
    customer = await register(client)
    r = await client.put(
        f"{API}/providers/me",
        json={"business_name": "Fake", "latitude": 7.0, "longitude": 80.0},
        headers=customer["headers"],
    )
    assert r.status_code == 403


async def test_provider_services_crud(client: AsyncClient) -> None:
    provider = await make_provider(client, None, categories=())
    plumber = await category_id(client, "Plumber")
    r = await client.post(
        f"{API}/providers/me/services",
        json={"category_id": plumber, "price_min": 5000, "price_max": 1000},
        headers=provider["headers"],
    )
    assert r.status_code == 422
    r = await client.post(
        f"{API}/providers/me/services",
        json={"category_id": plumber, "price_min": 1000, "price_max": 4500.5},
        headers=provider["headers"],
    )
    assert r.status_code == 201
    service = r.json()
    assert service["category"]["name"] == "Plumber"
    assert service["price_max"] == 4500.5  # JSON number, not a string

    r = await client.post(
        f"{API}/providers/me/services",
        json={"category_id": plumber, "price_min": 1, "price_max": 2},
        headers=provider["headers"],
    )
    assert r.status_code == 409

    sid = service["provider_service_id"]
    r = await client.patch(
        f"{API}/providers/me/services/{sid}",
        json={"price_min": 2000, "price_max": 6000},
        headers=provider["headers"],
    )
    assert r.status_code == 200 and r.json()["price_min"] == 2000
    r = await client.delete(f"{API}/providers/me/services/{sid}", headers=provider["headers"])
    assert r.status_code == 204
    r = await client.get(f"{API}/providers/me", headers=provider["headers"])
    assert r.json()["services"] == []


async def test_gps_search_sorted_by_distance_and_verified_only(
    client: AsyncClient, session_factory
) -> None:
    admin = await create_admin(session_factory)
    near = await make_provider(client, admin["headers"], location=NEAR_MATALE, business_name="Near")
    mid = await make_provider(client, admin["headers"], location=MATALE, business_name="Mid")
    await make_provider(client, None, location=MATALE, business_name="Unverified")
    await make_provider(client, admin["headers"], location=COLOMBO, business_name="Far")

    r = await client.get(
        f"{API}/providers/search", params={"lat": NEAR_MATALE[0], "lng": NEAR_MATALE[1]}
    )
    assert r.status_code == 200
    body = r.json()
    assert [p["business_name"] for p in body["items"]] == ["Near", "Mid"]
    assert body["total"] == 2
    assert body["items"][0]["distance_km"] == 0
    assert body["items"][1]["distance_km"] > 5
    assert body["items"][0]["provider_id"] == near["provider_id"]
    assert body["items"][1]["provider_id"] == mid["provider_id"]


async def test_search_includes_unverified_when_verification_disabled(
    client: AsyncClient, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "REQUIRE_PROVIDER_VERIFICATION", False)
    await make_provider(client, None, location=MATALE, business_name="Unverified")
    r = await client.get(f"{API}/providers/search", params={"lat": MATALE[0], "lng": MATALE[1]})
    assert [p["business_name"] for p in r.json()["items"]] == ["Unverified"]


async def test_manual_town_override_broadens_search(client: AsyncClient, session_factory) -> None:
    """A customer 7 km outside Matale can search the Matale hub, including providers
    registered in Matale whose workshop is outside the radius."""
    admin = await create_admin(session_factory)
    await make_provider(client, admin["headers"], location=MATALE, business_name="In Town")
    await make_provider(
        client, admin["headers"], location=KANDY, town="Matale", business_name="Matale-registered"
    )
    await make_provider(client, admin["headers"], location=KANDY, business_name="Kandy only")

    matale = await town_id(client, "Matale")
    r = await client.get(f"{API}/providers/search", params={"town_id": matale, "radius_km": 5})
    names = [p["business_name"] for p in r.json()["items"]]
    assert names == ["In Town", "Matale-registered"]

    # The town wins over GPS coordinates when both are sent
    r = await client.get(
        f"{API}/providers/search",
        params={"town_id": matale, "lat": KANDY[0], "lng": KANDY[1], "radius_km": 5},
    )
    assert [p["business_name"] for p in r.json()["items"]] == names


async def test_search_filters_mode_and_category(client: AsyncClient, session_factory) -> None:
    admin = await create_admin(session_factory)
    await make_provider(
        client,
        admin["headers"],
        categories=("Plumber",),
        home=True,
        shop=False,
        business_name="Pipes",
    )
    await make_provider(
        client,
        admin["headers"],
        categories=("Electronic Appliance Repair",),
        home=False,
        shop=True,
        business_name="Electro",
    )
    params = {"lat": MATALE[0], "lng": MATALE[1]}

    r = await client.get(
        f"{API}/providers/search", params={**params, "fulfillment_mode": "shop_visit"}
    )
    assert [p["business_name"] for p in r.json()["items"]] == ["Electro"]

    plumber = await category_id(client, "Plumber")
    r = await client.get(f"{API}/providers/search", params={**params, "category_id": plumber})
    assert [p["business_name"] for p in r.json()["items"]] == ["Pipes"]


async def test_search_requires_a_location(client: AsyncClient) -> None:
    r = await client.get(f"{API}/providers/search")
    assert r.status_code == 422
    r = await client.get(f"{API}/providers/search", params={"town_id": 99999})
    assert r.status_code == 404


async def test_public_profile_hides_deactivated_provider(
    client: AsyncClient, session_factory
) -> None:
    admin = await create_admin(session_factory)
    provider = await make_provider(client, admin["headers"])
    r = await client.get(f"{API}/providers/{provider['provider_id']}")
    assert r.status_code == 200
    assert r.json()["services"][0]["category"]["name"] == "Plumber"

    await client.patch(
        f"{API}/admin/users/{provider['user']['user_id']}/status",
        json={"is_active": False},
        headers=admin["headers"],
    )
    r = await client.get(f"{API}/providers/{provider['provider_id']}")
    assert r.status_code == 404
