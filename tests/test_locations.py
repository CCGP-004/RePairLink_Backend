import pytest
from httpx import AsyncClient

from app.services.geo import bounding_box, haversine_km
from tests.utils import API, COLOMBO, KANDY, NEAR_MATALE, create_admin, register


def test_haversine_colombo_to_kandy() -> None:
    # Straight-line distance Colombo -> Kandy is about 94 km.
    assert haversine_km(*COLOMBO, *KANDY) == pytest.approx(94, abs=3)
    assert haversine_km(*KANDY, *KANDY) == 0


def test_bounding_box_contains_radius() -> None:
    box = bounding_box(*KANDY, 10)
    assert box.min_lat < KANDY[0] < box.max_lat
    assert box.min_lng < KANDY[1] < box.max_lng
    # A point 10 km north is on the edge of the box.
    assert haversine_km(KANDY[0], KANDY[1], box.max_lat, KANDY[1]) == pytest.approx(10, rel=0.01)


async def test_list_and_filter_towns(client: AsyncClient) -> None:
    r = await client.get(f"{API}/locations/towns")
    assert r.status_code == 200
    names = [t["name"] for t in r.json()]
    assert "Matale" in names and names == sorted(names)

    r = await client.get(f"{API}/locations/towns", params={"q": "mat"})
    assert {t["name"] for t in r.json()} == {"Matale", "Matara"}

    # LIKE wildcards in the search term are matched literally
    r = await client.get(f"{API}/locations/towns", params={"q": "%"})
    assert r.json() == []


async def test_nearest_town_from_gps(client: AsyncClient) -> None:
    r = await client.get(
        f"{API}/locations/towns/nearest", params={"lat": NEAR_MATALE[0], "lng": NEAR_MATALE[1]}
    )
    assert r.status_code == 200
    body = r.json()
    assert body["town"]["name"] == "Matale"
    assert 5 < body["distance_km"] < 10


async def test_nearest_town_validates_coordinates(client: AsyncClient) -> None:
    r = await client.get(f"{API}/locations/towns/nearest", params={"lat": 120, "lng": 80})
    assert r.status_code == 422


async def test_admin_manages_towns_and_categories(client: AsyncClient, session_factory) -> None:
    admin = await create_admin(session_factory)
    customer = await register(client)

    town = {"name": "Rattota", "latitude": 7.5167, "longitude": 80.6833}
    r = await client.post(f"{API}/locations/towns", json=town, headers=customer["headers"])
    assert r.status_code == 403
    r = await client.post(f"{API}/locations/towns", json=town, headers=admin["headers"])
    assert r.status_code == 201
    r = await client.post(f"{API}/locations/towns", json=town, headers=admin["headers"])
    assert r.status_code == 409

    r = await client.post(
        f"{API}/categories", json={"name": "Roof Repair"}, headers=admin["headers"]
    )
    assert r.status_code == 201
    category_id = r.json()["category_id"]
    r = await client.post(
        f"{API}/categories", json={"name": "roof repair"}, headers=admin["headers"]
    )
    assert r.status_code == 409
    r = await client.delete(f"{API}/categories/{category_id}", headers=admin["headers"])
    assert r.status_code == 204

    r = await client.get(f"{API}/admin/logs", headers=admin["headers"])
    actions = [entry["action"] for entry in r.json()["items"]]
    assert {"town.create", "category.create", "category.delete"} <= set(actions)
