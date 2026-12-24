"""Helpers that drive the API the way the frontend would."""

from itertools import count
from typing import Any

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.security import create_access_token, hash_password
from app.models import User
from app.models.enums import UserRole

API = "/api/v1"
PASSWORD = "Secret123"
_ids = count(1)

# Real places used across tests
MATALE = (7.4675, 80.6234)
NEAR_MATALE = (7.52, 80.66)  # ~7 km outside Matale town
KANDY = (7.2906, 80.6337)
COLOMBO = (6.9271, 79.8612)


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def register(client: AsyncClient, role: str = "customer", **extra: Any) -> dict[str, Any]:
    """Register and log in; returns {"user": ..., "token": ..., "headers": ...}."""
    n = next(_ids)
    body = {
        "full_name": extra.pop("full_name", f"Test {role.title()} {n}"),
        "email": extra.pop("email", f"{role}{n}@example.com"),
        "phone": extra.pop("phone", "0771234567"),
        "password": PASSWORD,
        "role": role,
    }
    r = await client.post(f"{API}/auth/register", json=body)
    assert r.status_code == 201, r.text
    r = await client.post(f"{API}/auth/login", json={"email": body["email"], "password": PASSWORD})
    assert r.status_code == 200, r.text
    data = r.json()
    return {
        "user": data["user"],
        "token": data["access_token"],
        "headers": auth(data["access_token"]),
    }


async def create_admin(factory: async_sessionmaker[AsyncSession]) -> dict[str, Any]:
    async with factory() as db:
        user = User(
            full_name="Admin",
            email=f"admin{next(_ids)}@example.com",
            phone="0770000000",
            password_hash=hash_password(PASSWORD),
            role=UserRole.ADMIN,
        )
        db.add(user)
        await db.commit()
        token, _ = create_access_token(user.user_id, "admin")
        return {"user_id": user.user_id, "token": token, "headers": auth(token)}


async def category_id(client: AsyncClient, name: str) -> int:
    r = await client.get(f"{API}/categories")
    return next(c["category_id"] for c in r.json() if c["name"] == name)


async def town_id(client: AsyncClient, name: str) -> int:
    r = await client.get(f"{API}/locations/towns", params={"q": name})
    return next(t["town_id"] for t in r.json() if t["name"] == name)


async def make_provider(
    client: AsyncClient,
    admin_headers: dict[str, str] | None,
    *,
    location: tuple[float, float] | None = MATALE,
    town: str | None = None,
    categories: tuple[str, ...] = ("Plumber",),
    home: bool = True,
    shop: bool = False,
    business_name: str | None = None,
) -> dict[str, Any]:
    """Register a provider, create its profile and services, and verify it (if admin given)."""
    account = await register(client, "provider")
    profile: dict[str, Any] = {
        "business_name": business_name or f"{account['user']['full_name']} Repairs",
        "provider_type": "individual",
        "supports_home_visit": home,
        "supports_shop_visit": shop,
    }
    if location:
        profile["latitude"], profile["longitude"] = location
    if town:
        profile["town_id"] = await town_id(client, town)
    r = await client.put(f"{API}/providers/me", json=profile, headers=account["headers"])
    assert r.status_code == 201, r.text
    provider = r.json()
    for name in categories:
        r = await client.post(
            f"{API}/providers/me/services",
            json={
                "category_id": await category_id(client, name),
                "price_min": 1500,
                "price_max": 5000,
            },
            headers=account["headers"],
        )
        assert r.status_code == 201, r.text
    if admin_headers:
        r = await client.patch(
            f"{API}/admin/providers/{provider['provider_id']}/verification",
            json={"is_verified": True},
            headers=admin_headers,
        )
        assert r.status_code == 200, r.text
    return {**account, "provider_id": provider["provider_id"]}


async def create_request(
    client: AsyncClient,
    customer: dict[str, Any],
    provider: dict[str, Any],
    **overrides: Any,
) -> Any:
    body: dict[str, Any] = {
        "provider_id": provider["provider_id"],
        "category_id": await category_id(client, "Plumber"),
        "fulfillment_mode": "home_visit",
        "location_source": "gps",
        "latitude": NEAR_MATALE[0],
        "longitude": NEAR_MATALE[1],
        "description": "Kitchen pipe is leaking badly",
    }
    body.update(overrides)
    return await client.post(f"{API}/requests", json=body, headers=customer["headers"])
