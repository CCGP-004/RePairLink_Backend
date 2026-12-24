"""Real-time delivery over WebSockets (synchronous TestClient)."""

import time

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect, WebSocketState

from app.api.v1.ws import websocket_endpoint
from app.services.ws_manager import manager
from tests.utils import API, NEAR_MATALE, PASSWORD, register


def _account(tc: TestClient, role: str, email: str) -> dict:
    body = {
        "full_name": f"WS {role}",
        "email": email,
        "phone": "0771234567",
        "password": PASSWORD,
        "role": role,
    }
    assert tc.post(f"{API}/auth/register", json=body).status_code == 201
    data = tc.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD}).json()
    return {
        "token": data["access_token"],
        "headers": {"Authorization": f"Bearer {data['access_token']}"},
    }


def _receive(ws, event: str) -> dict:  # type: ignore[no-untyped-def]
    """Read messages until one with the given event arrives."""
    for _ in range(10):
        message = ws.receive_json()
        if message["event"] == event:
            return message["data"]
    raise AssertionError(f"no {event} message received")


def test_rejects_invalid_token(sync_client: TestClient) -> None:
    with (
        pytest.raises(WebSocketDisconnect) as exc,
        sync_client.websocket_connect(f"{API}/ws?token=garbage") as ws,
    ):
        ws.receive_json()
    assert exc.value.code == 1008


def test_ping_pong(sync_client: TestClient) -> None:
    customer = _account(sync_client, "customer", "ping@example.com")
    with sync_client.websocket_connect(f"{API}/ws?token={customer['token']}") as ws:
        assert ws.receive_json()["event"] == "connected"
        ws.send_json({"type": "ping"})
        assert ws.receive_json() == {"event": "pong", "data": {}}


def test_live_request_notifications(sync_client: TestClient, monkeypatch) -> None:
    from app.core.config import settings

    monkeypatch.setattr(settings, "REQUIRE_PROVIDER_VERIFICATION", False)
    tc = sync_client
    provider = _account(tc, "provider", "wsprov@example.com")
    customer = _account(tc, "customer", "wscust@example.com")
    r = tc.put(
        f"{API}/providers/me",
        json={
            "business_name": "Live Plumbing",
            "latitude": NEAR_MATALE[0],
            "longitude": NEAR_MATALE[1],
        },
        headers=provider["headers"],
    )
    provider_id = r.json()["provider_id"]
    plumber = next(
        c["category_id"] for c in tc.get(f"{API}/categories").json() if c["name"] == "Plumber"
    )
    tc.post(
        f"{API}/providers/me/services",
        json={"category_id": plumber, "price_min": 1000, "price_max": 3000},
        headers=provider["headers"],
    )

    with (
        tc.websocket_connect(f"{API}/ws?token={provider['token']}") as provider_ws,
        tc.websocket_connect(f"{API}/ws?token={customer['token']}") as customer_ws,
    ):
        assert provider_ws.receive_json()["event"] == "connected"
        assert customer_ws.receive_json()["event"] == "connected"

        # Customer sends a request -> provider is alerted immediately
        started = time.perf_counter()
        r = tc.post(
            f"{API}/requests",
            json={
                "provider_id": provider_id,
                "category_id": plumber,
                "fulfillment_mode": "home_visit",
                "location_source": "gps",
                "latitude": NEAR_MATALE[0],
                "longitude": NEAR_MATALE[1],
                "is_emergency": True,
                "description": "Burst pipe, water everywhere",
            },
            headers=customer["headers"],
        )
        assert r.status_code == 201, r.text
        rid = r.json()["request_id"]
        note = _receive(provider_ws, "notification")
        assert note["type"] == "request.created" and note["request_id"] == rid

        # Provider accepts -> customer gets the notification and the status change
        tc.post(f"{API}/requests/{rid}/accept", headers=provider["headers"])
        note = _receive(customer_ws, "notification")
        assert note["type"] == "request.accepted"
        status = _receive(customer_ws, "request.status_changed")
        assert status == {**status, "request_id": rid, "status": "accepted"}
        assert _receive(provider_ws, "request.status_changed")["status"] == "accepted"

        # Inspection fee is pushed to the customer
        tc.post(
            f"{API}/requests/{rid}/inspection-fees",
            json={"amount": 1500, "reason": "Second visit needed"},
            headers=provider["headers"],
        )
        fee = _receive(customer_ws, "request.inspection_fee_added")
        assert fee["amount"] == 1500 and fee["request_id"] == rid

        # Proposal target: updates reach connected users within 2 seconds
        assert time.perf_counter() - started < 2


class _DroppedSocket:
    """A socket whose client vanished without a close frame (closed tab, lost network)."""

    client_state = WebSocketState.CONNECTED

    def __init__(self) -> None:
        self.sent: list[dict] = []

    async def accept(self) -> None:
        pass

    async def send_json(self, message: dict) -> None:
        self.sent.append(message)

    async def receive_json(self) -> dict:
        raise WebSocketDisconnect(code=1006)

    async def close(self, code: int = 1000, reason: str | None = None) -> None:
        raise WebSocketDisconnect(code=1006)


async def test_dropped_client_does_not_raise(client, session_factory) -> None:  # type: ignore[no-untyped-def]
    account = await register(client)
    socket = _DroppedSocket()

    # Used to raise WebSocketDisconnect from the final websocket.close().
    await websocket_endpoint(socket, session_factory, token=account["token"])  # type: ignore[arg-type]

    assert socket.sent[0]["event"] == "connected"
    assert not manager.is_online(account["user"]["user_id"])
