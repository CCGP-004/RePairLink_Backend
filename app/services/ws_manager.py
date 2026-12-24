"""In-memory registry of open WebSocket connections, keyed by user id.

A user can have several connections (multiple tabs/devices); every event is sent to all
of them. This works for a single API process. To run several workers or servers, put a
pub/sub broker (e.g. Redis) behind `send_to_user` so every process receives each event.
"""

import asyncio
import contextlib
import logging
from collections import defaultdict
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class ConnectionManager:
    def __init__(self) -> None:
        self._connections: dict[int, set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def connect(self, user_id: int, websocket: WebSocket) -> None:
        async with self._lock:
            self._connections[user_id].add(websocket)

    async def disconnect(self, user_id: int, websocket: WebSocket) -> None:
        async with self._lock:
            sockets = self._connections.get(user_id)
            if sockets is None:
                return
            sockets.discard(websocket)
            if not sockets:
                del self._connections[user_id]

    async def close_user(self, user_id: int, reason: str = "Account deactivated") -> None:
        """Close every open connection of a user (e.g. when an admin deactivates them)."""
        async with self._lock:
            sockets = self._connections.pop(user_id, set())
        for ws in sockets:
            with contextlib.suppress(Exception):
                await ws.close(code=1008, reason=reason)

    def is_online(self, user_id: int) -> bool:
        return bool(self._connections.get(user_id))

    def online_count(self) -> int:
        return len(self._connections)

    async def send_to_user(self, user_id: int, event: str, data: dict[str, Any]) -> None:
        sockets = list(self._connections.get(user_id, ()))
        if not sockets:
            return
        message = {"event": event, "data": data}
        results = await asyncio.gather(
            *(ws.send_json(message) for ws in sockets), return_exceptions=True
        )
        for ws, result in zip(sockets, results, strict=True):
            if isinstance(result, Exception):
                logger.info("Dropping dead websocket for user %s: %s", user_id, result)
                await self.disconnect(user_id, ws)


manager = ConnectionManager()
