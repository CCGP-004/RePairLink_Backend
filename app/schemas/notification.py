from datetime import datetime

from pydantic import BaseModel

from app.schemas.common import ORMModel


class NotificationOut(ORMModel):
    notification_id: int
    user_id: int
    request_id: int | None
    type: str
    message: str
    is_read: bool
    created_at: datetime


class UnreadCount(BaseModel):
    unread: int
