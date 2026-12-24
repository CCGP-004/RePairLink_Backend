from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status
from sqlalchemy import exists, func, or_, select

from app.api.deps import AdminUser, DbSession
from app.models import ServiceProvider, ServiceRequest, Town
from app.schemas.location import NearestTownOut, TownCreate, TownOut, TownUpdate
from app.services.audit import log_admin_action
from app.services.geo import haversine_km
from app.services.text import escape_like

router = APIRouter(prefix="/locations", tags=["Locations"])


async def _get_town(db: DbSession, town_id: int) -> Town:
    town = await db.get(Town, town_id)
    if town is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Town not found")
    return town


@router.get("/towns", response_model=list[TownOut])
async def list_towns(
    db: DbSession, q: Annotated[str | None, Query(max_length=100)] = None
) -> list[Town]:
    """Towns for the manual town selector (optionally filtered by name)."""
    stmt = select(Town).order_by(Town.name)
    if q:
        stmt = stmt.where(Town.name.ilike(f"%{escape_like(q.strip())}%", escape="\\"))
    return list((await db.scalars(stmt)).all())


@router.get("/towns/nearest", response_model=NearestTownOut)
async def nearest_town(
    db: DbSession,
    lat: Annotated[float, Query(ge=-90, le=90)],
    lng: Annotated[float, Query(ge=-180, le=180)],
) -> NearestTownOut:
    """Resolve live GPS coordinates to the closest known town (e.g. to show "near Matale")."""
    towns = (await db.scalars(select(Town))).all()
    if not towns:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No towns have been set up yet")
    distance, town = min(
        ((haversine_km(lat, lng, t.latitude, t.longitude), t) for t in towns),
        key=lambda pair: pair[0],
    )
    return NearestTownOut(town=TownOut.model_validate(town), distance_km=round(distance, 2))


@router.get("/towns/{town_id}", response_model=TownOut)
async def get_town(town_id: int, db: DbSession) -> Town:
    return await _get_town(db, town_id)


@router.post("/towns", response_model=TownOut, status_code=status.HTTP_201_CREATED)
async def create_town(data: TownCreate, db: DbSession, admin: AdminUser) -> Town:
    if await db.scalar(select(Town.town_id).where(func.lower(Town.name) == data.name.lower())):
        raise HTTPException(status.HTTP_409_CONFLICT, "A town with this name already exists")
    town = Town(**data.model_dump())
    db.add(town)
    await db.flush()
    log_admin_action(db, admin, action="town.create", target_type="town", target_id=town.town_id)
    await db.commit()
    return town


@router.patch("/towns/{town_id}", response_model=TownOut)
async def update_town(town_id: int, data: TownUpdate, db: DbSession, admin: AdminUser) -> Town:
    town = await _get_town(db, town_id)
    changes = data.model_dump(exclude_unset=True, exclude_none=True)
    if "name" in changes and await db.scalar(
        select(Town.town_id).where(
            func.lower(Town.name) == changes["name"].lower(), Town.town_id != town_id
        )
    ):
        raise HTTPException(status.HTTP_409_CONFLICT, "A town with this name already exists")
    for field, value in changes.items():
        setattr(town, field, value)
    log_admin_action(db, admin, action="town.update", target_type="town", target_id=town_id)
    await db.commit()
    return town


@router.delete("/towns/{town_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_town(town_id: int, db: DbSession, admin: AdminUser) -> Response:
    town = await _get_town(db, town_id)
    in_use = await db.scalar(
        select(
            or_(
                exists().where(ServiceProvider.town_id == town_id),
                exists().where(ServiceRequest.town_id == town_id),
            )
        )
    )
    if in_use:
        raise HTTPException(status.HTTP_409_CONFLICT, "Town is used by providers or requests")
    await db.delete(town)
    log_admin_action(db, admin, action="town.delete", target_type="town", target_id=town_id)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
