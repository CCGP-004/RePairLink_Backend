from httpx import AsyncClient

from tests.utils import API, PASSWORD, auth, register


async def test_register_login_and_me(client: AsyncClient) -> None:
    account = await register(client, "customer", email="Nimal@Example.com")
    assert account["user"]["email"] == "nimal@example.com"
    assert account["user"]["role"] == "customer"

    r = await client.get(f"{API}/auth/me", headers=account["headers"])
    assert r.status_code == 200
    assert r.json()["user_id"] == account["user"]["user_id"]
    assert "password_hash" not in r.json()


async def test_register_duplicate_email_conflicts(client: AsyncClient) -> None:
    await register(client, email="dup@example.com")
    r = await client.post(
        f"{API}/auth/register",
        json={
            "full_name": "Other",
            "email": "DUP@example.com",
            "phone": "0711111111",
            "password": PASSWORD,
        },
    )
    assert r.status_code == 409


async def test_cannot_self_register_as_admin(client: AsyncClient) -> None:
    r = await client.post(
        f"{API}/auth/register",
        json={
            "full_name": "Sneaky",
            "email": "sneaky@example.com",
            "phone": "0711111111",
            "password": PASSWORD,
            "role": "admin",
        },
    )
    assert r.status_code == 422


async def test_weak_password_rejected(client: AsyncClient) -> None:
    r = await client.post(
        f"{API}/auth/register",
        json={
            "full_name": "Weak",
            "email": "weak@example.com",
            "phone": "0711111111",
            "password": "password",
        },
    )
    assert r.status_code == 422


async def test_wrong_password_and_unknown_email(client: AsyncClient) -> None:
    await register(client, email="kamal@example.com")
    r = await client.post(
        f"{API}/auth/login", json={"email": "kamal@example.com", "password": "Nope1234"}
    )
    assert r.status_code == 401
    r = await client.post(
        f"{API}/auth/login", json={"email": "ghost@example.com", "password": PASSWORD}
    )
    assert r.status_code == 401


async def test_oauth2_form_login(client: AsyncClient) -> None:
    await register(client, email="form@example.com")
    r = await client.post(
        f"{API}/auth/token", data={"username": "form@example.com", "password": PASSWORD}
    )
    assert r.status_code == 200
    assert r.json()["token_type"] == "bearer"


async def test_invalid_token_rejected(client: AsyncClient) -> None:
    r = await client.get(f"{API}/auth/me", headers=auth("not-a-token"))
    assert r.status_code == 401
    r = await client.get(f"{API}/auth/me")
    assert r.status_code == 401


async def test_update_profile_and_change_password(client: AsyncClient) -> None:
    account = await register(client, email="sunil@example.com")
    r = await client.patch(
        f"{API}/users/me", json={"full_name": "Sunil Perera"}, headers=account["headers"]
    )
    assert r.status_code == 200
    assert r.json()["full_name"] == "Sunil Perera"

    r = await client.post(
        f"{API}/users/me/change-password",
        json={"current_password": "Wrong1234", "new_password": "NewPass123"},
        headers=account["headers"],
    )
    assert r.status_code == 400
    r = await client.post(
        f"{API}/users/me/change-password",
        json={"current_password": PASSWORD, "new_password": "NewPass123"},
        headers=account["headers"],
    )
    assert r.status_code == 200
    r = await client.post(
        f"{API}/auth/login", json={"email": "sunil@example.com", "password": "NewPass123"}
    )
    assert r.status_code == 200
