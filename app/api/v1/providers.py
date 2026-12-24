from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status
from sqlalchemy import and_, exists, false, or_, select
from sqlalchemy.orm import selectinload

from app.api.deps import CurrentProvider, DbSession, PageParams, ProviderUser
from app.api.pagination import paginate
from app.core.config import settings
from app.models import ProviderService, Review, ServiceCategory, ServiceProvider, Town, User
from app.models.enums import FulfillmentMode
from app.schemas.common import Page
from app.schemas.provider import (
    ProviderOut,
    ProviderProfileIn,
    ProviderSearchResult,
    ProviderServiceIn,
    ProviderServiceOut,
    ProviderServiceUpdate,
)
from app.schemas.request import ProviderReviewOut
from app.services.geo import bounding_box, haversine_km

router = APIRouter(prefix="/providers", tags=["Service providers"])

PROVIDER_LOAD_OPTIONS = (
    selectinload(ServiceProvider.town),
    selectinload(ServiceProvider.services).selectinload(ProviderService.category),
)


async def load_provider(db: DbSession, provider_id: int) -> ServiceProvider | None:
    stmt = (
        select(ServiceProvider)
        .where(ServiceProvider.provider_id == provider_id)
        .options(*PROVIDER_LOAD_OPTIONS)
        .execution_options(populate_existing=True)
    )
    return await db.scalar(stmt)


async def _require_town(db: DbSession, town_id: int) -> Town:
    town = await db.get(Town, town_id)
    if town is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Town not found")
    return town


# ---------------------------------------------------------------- search & public profile


@router.get("/search", response_model=Page[ProviderSearchResult])
async def search_providers(
    db: DbSession,
    lat: Annotated[float | None, Query(ge=-90, le=90, description="Live GPS latitude")] = None,
    lng: Annotated[float | None, Query(ge=-180, le=180, description="Live GPS longitude")] = None,
    town_id: Annotated[
        int | None, Query(description="Manual town override, e.g. Matale. Wins over GPS.")
    ] = None,
    category_id: int | None = None,
    fulfillment_mode: FulfillmentMode | None = None,
    radius_km: Annotated[float | None, Query(gt=0)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[ProviderSearchResult]:
    """Find providers near the customer's live GPS position, or around a town they picked.

    With a manual town, providers registered in that town are always included, even if
    they are outside the radius, so customers can broaden their search to a main hub.
    Results are sorted by distance, then rating.
    """
    radius = min(radius_km or settings.DEFAULT_SEARCH_RADIUS_KM, settings.MAX_SEARCH_RADIUS_KM)

    if town_id is not None:
        town = await _require_town(db, town_id)
        center_lat, center_lng = town.latitude, town.longitude
    elif lat is not None and lng is not None:
        center_lat, center_lng = lat, lng
    else:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Give either lat and lng (live GPS) or town_id (manual town)",
        )

    box = bounding_box(center_lat, center_lng, radius)
    in_box = and_(
        ServiceProvider.latitude.between(box.min_lat, box.max_lat),
        ServiceProvider.longitude.between(box.min_lng, box.max_lng),
    )
    in_town = ServiceProvider.town_id == town_id if town_id is not None else false()

    stmt = (
        select(ServiceProvider)
        .join(User, User.user_id == ServiceProvider.user_id)
        .where(User.is_active.is_(True), or_(in_box, in_town))
        .options(*PROVIDER_LOAD_OPTIONS)
    )
    if settings.REQUIRE_PROVIDER_VERIFICATION:
        stmt = stmt.where(ServiceProvider.is_verified.is_(True))
    if fulfillment_mode == FulfillmentMode.HOME_VISIT:
        stmt = stmt.where(ServiceProvider.supports_home_visit.is_(True))
    elif fulfillment_mode == FulfillmentMode.SHOP_VISIT:
        stmt = stmt.where(ServiceProvider.supports_shop_visit.is_(True))
    if category_id is not None:
        stmt = stmt.where(
            exists().where(
                ProviderService.provider_id == ServiceProvider.provider_id,
                ProviderService.category_id == category_id,
            )
        )

    matches: list[tuple[float | None, ServiceProvider]] = []
    for provider in (await db.scalars(stmt)).all():
        if provider.latitude is not None and provider.longitude is not None:
            distance = haversine_km(center_lat, center_lng, provider.latitude, provider.longitude)
        else:
            distance = None
        same_town = town_id is not None and provider.town_id == town_id
        if same_town or (distance is not None and distance <= radius):
            matches.append((distance, provider))

    matches.sort(key=lambda m: (m[0] is None, m[0] or 0.0, -float(m[1].avg_rating)))
    page = matches[offset : offset + limit]
    items = [
        ProviderSearchResult.model_validate(p).model_copy(
            update={"distance_km": round(d, 2) if d is not None else None}
        )
        for d, p in page
    ]
    return Page(items=items, total=len(matches), limit=limit, offset=offset)


# ---------------------------------------------------------------- own profile (provider)


@router.get("/me", response_model=ProviderOut)
async def get_my_profile(provider: CurrentProvider, db: DbSession) -> ServiceProvider:
    return await load_provider(db, provider.provider_id)  # type: ignore[return-value]


@router.put("/me", response_model=ProviderOut)
async def upsert_my_profile(
    data: ProviderProfileIn, user: ProviderUser, db: DbSession, response: Response
) -> ServiceProvider:
    """Create or update your provider profile (business details, visit modes, location)."""
    values = data.model_dump()
    if data.town_id is not None:
        town = await _require_town(db, data.town_id)
        if data.latitude is None:
            # No exact shop/base location given: use the town centre.
            values["latitude"], values["longitude"] = town.latitude, town.longitude

    provider = await db.scalar(
        select(ServiceProvider).where(ServiceProvider.user_id == user.user_id)
    )
    if provider is None:
        provider = ServiceProvider(user_id=user.user_id, **values)
        db.add(provider)
        response.status_code = status.HTTP_201_CREATED
    else:
        for field, value in values.items():
            setattr(provider, field, value)
    await db.commit()
    return await load_provider(db, provider.provider_id)  # type: ignore[return-value]


@router.post("/me/services", response_model=ProviderServiceOut, status_code=status.HTTP_201_CREATED)
async def add_service(
    data: ProviderServiceIn, provider: CurrentProvider, db: DbSession
) -> ProviderService:
    """Offer a service category with a price range."""
    if await db.get(ServiceCategory, data.category_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Category not found")
    duplicate = await db.scalar(
        select(ProviderService.provider_service_id).where(
            ProviderService.provider_id == provider.provider_id,
            ProviderService.category_id == data.category_id,
        )
    )
    if duplicate:
        raise HTTPException(status.HTTP_409_CONFLICT, "You already offer this category")
    item = ProviderService(provider_id=provider.provider_id, **data.model_dump())
    db.add(item)
    await db.commit()
    return await _load_service(db, item.provider_service_id)


async def _load_service(db: DbSession, provider_service_id: int) -> ProviderService:
    stmt = (
        select(ProviderService)
        .where(ProviderService.provider_service_id == provider_service_id)
        .options(selectinload(ProviderService.category))
        .execution_options(populate_existing=True)
    )
    return (await db.scalars(stmt)).one()


async def _own_service(
    db: DbSession, provider: ServiceProvider, provider_service_id: int
) -> ProviderService:
    item = await db.get(ProviderService, provider_service_id)
    if item is None or item.provider_id != provider.provider_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Service not found")
    return item


@router.patch("/me/services/{provider_service_id}", response_model=ProviderServiceOut)
async def update_service(
    provider_service_id: int,
    data: ProviderServiceUpdate,
    provider: CurrentProvider,
    db: DbSession,
) -> ProviderService:
    item = await _own_service(db, provider, provider_service_id)
    item.price_min, item.price_max = data.price_min, data.price_max
    await db.commit()
    return await _load_service(db, provider_service_id)


@router.delete("/me/services/{provider_service_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_service(
    provider_service_id: int, provider: CurrentProvider, db: DbSession
) -> Response:
    item = await _own_service(db, provider, provider_service_id)
    await db.delete(item)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------- public profile


async def _public_provider(db: DbSession, provider_id: int) -> ServiceProvider:
    provider = await load_provider(db, provider_id)
    if provider is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Provider not found")
    owner = await db.get(User, provider.user_id)
    if owner is None or not owner.is_active:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Provider not found")
    return provider


@router.get("/{provider_id}", response_model=ProviderOut)
async def get_provider(provider_id: int, db: DbSession) -> ServiceProvider:
    """Public provider profile: business details, services, price ranges and rating."""
    return await _public_provider(db, provider_id)


@router.get("/{provider_id}/reviews", response_model=Page[ProviderReviewOut])
async def list_provider_reviews(
    provider_id: int, db: DbSession, page: PageParams
) -> Page[ProviderReviewOut]:
    await _public_provider(db, provider_id)
    stmt = (
        select(Review)
        .where(Review.provider_id == provider_id)
        .options(selectinload(Review.customer))
        .order_by(Review.created_at.desc(), Review.review_id.desc())
    )
    items, total = await paginate(db, stmt, page)
    return Page(
        items=[ProviderReviewOut.model_validate(r) for r in items],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )
