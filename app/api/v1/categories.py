from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import exists, func, or_, select

from app.api.deps import AdminUser, DbSession
from app.models import ProviderService, ServiceCategory, ServiceRequest
from app.schemas.location import CategoryCreate, CategoryOut, CategoryUpdate
from app.services.audit import log_admin_action

router = APIRouter(prefix="/categories", tags=["Service categories"])


async def _get_category(db: DbSession, category_id: int) -> ServiceCategory:
    category = await db.get(ServiceCategory, category_id)
    if category is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Category not found")
    return category


async def _name_taken(db: DbSession, name: str, exclude_id: int | None = None) -> bool:
    stmt = select(ServiceCategory.category_id).where(
        func.lower(ServiceCategory.name) == name.lower()
    )
    if exclude_id is not None:
        stmt = stmt.where(ServiceCategory.category_id != exclude_id)
    return (await db.scalar(stmt)) is not None


@router.get("", response_model=list[CategoryOut])
async def list_categories(db: DbSession) -> list[ServiceCategory]:
    return list((await db.scalars(select(ServiceCategory).order_by(ServiceCategory.name))).all())


@router.get("/{category_id}", response_model=CategoryOut)
async def get_category(category_id: int, db: DbSession) -> ServiceCategory:
    return await _get_category(db, category_id)


@router.post("", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
async def create_category(data: CategoryCreate, db: DbSession, admin: AdminUser) -> ServiceCategory:
    if await _name_taken(db, data.name):
        raise HTTPException(status.HTTP_409_CONFLICT, "A category with this name already exists")
    category = ServiceCategory(**data.model_dump())
    db.add(category)
    await db.flush()
    log_admin_action(
        db, admin, action="category.create", target_type="category", target_id=category.category_id
    )
    await db.commit()
    return category


@router.patch("/{category_id}", response_model=CategoryOut)
async def update_category(
    category_id: int, data: CategoryUpdate, db: DbSession, admin: AdminUser
) -> ServiceCategory:
    category = await _get_category(db, category_id)
    changes = data.model_dump(exclude_unset=True)
    if changes.get("name") and await _name_taken(db, changes["name"], exclude_id=category_id):
        raise HTTPException(status.HTTP_409_CONFLICT, "A category with this name already exists")
    for field, value in changes.items():
        if field == "name" and value is None:
            continue
        setattr(category, field, value)
    log_admin_action(
        db, admin, action="category.update", target_type="category", target_id=category_id
    )
    await db.commit()
    return category


@router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_category(category_id: int, db: DbSession, admin: AdminUser) -> Response:
    category = await _get_category(db, category_id)
    in_use = await db.scalar(
        select(
            or_(
                exists().where(ProviderService.category_id == category_id),
                exists().where(ServiceRequest.category_id == category_id),
            )
        )
    )
    if in_use:
        raise HTTPException(status.HTTP_409_CONFLICT, "Category is used by providers or requests")
    await db.delete(category)
    log_admin_action(
        db, admin, action="category.delete", target_type="category", target_id=category_id
    )
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
