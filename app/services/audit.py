from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AdminLog, User


def log_admin_action(
    db: AsyncSession,
    admin: User,
    *,
    action: str,
    target_type: str,
    target_id: int,
    details: str | None = None,
) -> AdminLog:
    """Add an audit entry; it is committed together with the admin's change."""
    entry = AdminLog(
        admin_id=admin.user_id,
        action=action,
        target_type=target_type,
        target_id=target_id,
        details=details,
    )
    db.add(entry)
    return entry
