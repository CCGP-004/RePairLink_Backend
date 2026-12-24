from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select, update

from app.api.deps import CurrentUser, DbSession, PageParams
from app.api.pagination import paginate
from app.models import Notification
from app.schemas.common import Message, Page
from app.schemas.notification import NotificationOut, UnreadCount

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("", response_model=Page[NotificationOut])
async def list_notifications(
    user: CurrentUser, db: DbSession, page: PageParams, unread_only: bool = False
) -> Page[NotificationOut]:
    stmt = select(Notification).where(Notification.user_id == user.user_id)
    if unread_only:
        stmt = stmt.where(Notification.is_read.is_(False))
    stmt = stmt.order_by(Notification.created_at.desc(), Notification.notification_id.desc())
    items, total = await paginate(db, stmt, page)
    return Page(
        items=[NotificationOut.model_validate(n) for n in items],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


@router.get("/unread-count", response_model=UnreadCount)
async def unread_count(user: CurrentUser, db: DbSession) -> UnreadCount:
    count = await db.scalar(
        select(func.count(Notification.notification_id)).where(
            Notification.user_id == user.user_id, Notification.is_read.is_(False)
        )
    )
    return UnreadCount(unread=int(count or 0))


@router.post("/{notification_id}/read", response_model=NotificationOut)
async def mark_read(notification_id: int, user: CurrentUser, db: DbSession) -> Notification:
    note = await db.get(Notification, notification_id)
    if note is None or note.user_id != user.user_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Notification not found")
    note.is_read = True
    await db.commit()
    return note


@router.post("/read-all", response_model=Message)
async def mark_all_read(user: CurrentUser, db: DbSession) -> Message:
    result = await db.execute(
        update(Notification)
        .where(Notification.user_id == user.user_id, Notification.is_read.is_(False))
        .values(is_read=True)
    )
    await db.commit()
    return Message(detail=f"Marked {result.rowcount} notifications as read")
