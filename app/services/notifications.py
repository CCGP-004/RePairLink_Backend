"""Stored notifications plus live WebSocket delivery.

Usage inside an endpoint:

    note = add_notification(db, user_id=..., type="request.accepted", message=..., request_id=...)
    await db.commit()                 # persist the change and the notification together
    await publish_notifications([note])

Publishing happens only after the commit, so clients never hear about a change that
was rolled back.
"""

from collections.abc import Iterable

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Notification, ServiceRequest
from app.schemas.notification import NotificationOut
from app.services.ws_manager import manager

EVENT_NOTIFICATION = "notification"
EVENT_REQUEST_STATUS = "request.status_changed"
EVENT_INSPECTION_FEE = "request.inspection_fee_added"


def add_notification(
    db: AsyncSession,
    *,
    user_id: int,
    type: str,
    message: str,
    request_id: int | None = None,
) -> Notification:
    note = Notification(user_id=user_id, type=type, message=message, request_id=request_id)
    db.add(note)
    return note


async def publish_notifications(notes: Iterable[Notification]) -> None:
    for note in notes:
        payload = NotificationOut.model_validate(note).model_dump(mode="json")
        await manager.send_to_user(note.user_id, EVENT_NOTIFICATION, payload)


async def publish_request_status(request: ServiceRequest, provider_user_id: int) -> None:
    """Tell both parties (all their open tabs) that a request's status changed."""
    data = {
        "request_id": request.request_id,
        "status": request.status.value,
        "updated_at": request.updated_at.isoformat() if request.updated_at else None,
    }
    for user_id in {request.customer_id, provider_user_id}:
        await manager.send_to_user(user_id, EVENT_REQUEST_STATUS, data)
