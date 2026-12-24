"""Real-time channel.

Connect with:  ws://<host>/api/v1/ws?token=<JWT access token>

Server -> client messages are JSON objects  {"event": ..., "data": {...}}:
  - "connected"                     {"user_id", "role"}
  - "notification"                  a stored notification (see NotificationOut)
  - "request.status_changed"        {"request_id", "status", "updated_at"}
  - "request.inspection_fee_added"  the new inspection fee (see InspectionFeeOut)
  - "pong"                          reply to {"type": "ping"}

Browsers cannot set an Authorization header on WebSocket connections, so the token is
passed as a query parameter. Always use wss:// (TLS) outside local development.
"""

import contextlib
from typing import Annotated

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect, status
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starlette.websockets import WebSocketState

from app.api.deps import get_user_from_token
from app.db.session import get_session_factory
from app.services.ws_manager import manager

router = APIRouter(tags=["Real-time"])


@router.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    session_factory: Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)],
    token: str = Query(...),
) -> None:
    # Use a short-lived session: do not hold a DB connection for the socket's lifetime.
    async with session_factory() as db:
        user = await get_user_from_token(db, token)
    if user is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Invalid token")
        return

    await websocket.accept()
    await manager.connect(user.user_id, websocket)
    try:
        await websocket.send_json(
            {"event": "connected", "data": {"user_id": user.user_id, "role": user.role.value}}
        )
        while True:
            message = await websocket.receive_json()
            if isinstance(message, dict) and message.get("type") == "ping":
                await websocket.send_json({"event": "pong", "data": {}})
    except (WebSocketDisconnect, ValueError):
        pass
    finally:
        await manager.disconnect(user.user_id, websocket)
        # Close from our side only if the socket is still open. If the client already went
        # away (closed tab, dropped network), closing again raises WebSocketDisconnect.
        if websocket.client_state == WebSocketState.CONNECTED:
            with contextlib.suppress(WebSocketDisconnect, RuntimeError):
                await websocket.close()
