from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import Pagination


async def paginate(db: AsyncSession, stmt: Select[Any], page: Pagination) -> tuple[list[Any], int]:
    """Run `stmt` for one page and return (items, total matching rows)."""
    total = await db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    items = (await db.scalars(stmt.limit(page.limit).offset(page.offset))).all()
    return list(items), int(total or 0)
