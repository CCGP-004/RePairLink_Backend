"""Service request workflow (UC02, UC03, UC04, UC05 rating, UC07 inspection fee).

Status flow:  pending --accept--> accepted --complete--> completed
                      --reject--> rejected
"""

from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.api.deps import (
    CurrentProvider,
    CurrentUser,
    CustomerUser,
    DbSession,
    PageParams,
)
from app.api.pagination import paginate
from app.core.config import settings
from app.models import (
    InspectionFee,
    ProviderService,
    Review,
    ServiceCategory,
    ServiceProvider,
    ServiceRequest,
    Town,
    User,
)
from app.models.enums import FulfillmentMode, LocationSource, RequestStatus, UserRole
from app.schemas.common import Page
from app.schemas.request import (
    InspectionFeeCreate,
    InspectionFeeOut,
    RejectIn,
    ReviewCreate,
    ReviewOut,
    ServiceRequestCreate,
    ServiceRequestDetail,
    ServiceRequestOut,
)
from app.schemas.user import ContactOut
from app.services.notifications import (
    EVENT_INSPECTION_FEE,
    add_notification,
    publish_notifications,
    publish_request_status,
)
from app.services.ws_manager import manager

router = APIRouter(prefix="/requests", tags=["Service requests"])

MODE_LABELS = {FulfillmentMode.HOME_VISIT: "home visit", FulfillmentMode.SHOP_VISIT: "shop visit"}
CONTACT_VISIBLE = {RequestStatus.ACCEPTED, RequestStatus.COMPLETED}

REQUEST_LOAD_OPTIONS = (
    selectinload(ServiceRequest.customer),
    selectinload(ServiceRequest.provider).selectinload(ServiceProvider.user),
    selectinload(ServiceRequest.category),
    selectinload(ServiceRequest.town),
    selectinload(ServiceRequest.inspection_fees),
    selectinload(ServiceRequest.review),
)


# ---------------------------------------------------------------- helpers


async def load_request(db: DbSession, request_id: int) -> ServiceRequest | None:
    stmt = (
        select(ServiceRequest)
        .where(ServiceRequest.request_id == request_id)
        .options(*REQUEST_LOAD_OPTIONS)
        .execution_options(populate_existing=True)
    )
    return await db.scalar(stmt)


def _can_view(user: User, req: ServiceRequest) -> bool:
    if user.role == UserRole.ADMIN:
        return True
    if user.role == UserRole.CUSTOMER:
        return req.customer_id == user.user_id
    return req.provider.user_id == user.user_id


async def _get_visible_request(db: DbSession, user: User, request_id: int) -> ServiceRequest:
    req = await load_request(db, request_id)
    if req is None or not _can_view(user, req):
        # 404 rather than 403 so request ids of other users are not revealed.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found")
    return req


async def _lock_provider_request(
    db: DbSession, provider: ServiceProvider, request_id: int
) -> ServiceRequest:
    """Load the request row FOR UPDATE so two concurrent actions cannot both succeed."""
    req = await db.scalar(
        select(ServiceRequest).where(ServiceRequest.request_id == request_id).with_for_update()
    )
    if req is None or req.provider_id != provider.provider_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found")
    return req


def _require_status(req: ServiceRequest, *allowed: RequestStatus) -> None:
    if req.status not in allowed:
        names = " or ".join(s.value for s in allowed)
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Request is {req.status.value}; this action needs it to be {names}",
        )


def _to_contact(user: User) -> ContactOut:
    return ContactOut(full_name=user.full_name, phone=user.phone, email=user.email)


def to_detail(req: ServiceRequest, viewer: User) -> ServiceRequestDetail:
    base = ServiceRequestOut.model_validate(req).model_dump()
    show_contacts = req.status in CONTACT_VISIBLE or viewer.role == UserRole.ADMIN
    return ServiceRequestDetail(
        **base,
        inspection_fees=[InspectionFeeOut.model_validate(f) for f in req.inspection_fees],
        total_inspection_fee=sum((f.amount for f in req.inspection_fees), Decimal("0")),
        review=ReviewOut.model_validate(req.review) if req.review else None,
        customer_contact=_to_contact(req.customer) if show_contacts else None,
        provider_contact=_to_contact(req.provider.user) if show_contacts else None,
    )


async def _transition(
    db: DbSession,
    req: ServiceRequest,
    provider: ServiceProvider,
    new_status: RequestStatus,
    *,
    note_type: str,
    message: str,
) -> None:
    req.status = new_status
    note = add_notification(
        db, user_id=req.customer_id, type=note_type, message=message, request_id=req.request_id
    )
    await db.commit()
    await publish_notifications([note])
    await publish_request_status(req, provider.user_id)


# ---------------------------------------------------------------- customer: create


@router.post("", response_model=ServiceRequestDetail, status_code=status.HTTP_201_CREATED)
async def create_request(
    data: ServiceRequestCreate, user: CustomerUser, db: DbSession
) -> ServiceRequestDetail:
    """Send a repair request to a provider (home or shop visit, GPS or manual town)."""
    provider = await db.get(ServiceProvider, data.provider_id)
    owner = await db.get(User, provider.user_id) if provider else None
    if provider is None or owner is None or not owner.is_active:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Provider not found")
    if settings.REQUIRE_PROVIDER_VERIFICATION and not provider.is_verified:
        raise HTTPException(status.HTTP_409_CONFLICT, "This provider is not verified yet")
    if data.fulfillment_mode == FulfillmentMode.HOME_VISIT and not provider.supports_home_visit:
        raise HTTPException(status.HTTP_409_CONFLICT, "This provider does not do home visits")
    if data.fulfillment_mode == FulfillmentMode.SHOP_VISIT and not provider.supports_shop_visit:
        raise HTTPException(status.HTTP_409_CONFLICT, "This provider does not accept shop visits")

    category = await db.get(ServiceCategory, data.category_id)
    if category is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Category not found")
    offers = await db.scalar(
        select(ProviderService.provider_service_id).where(
            ProviderService.provider_id == provider.provider_id,
            ProviderService.category_id == category.category_id,
        )
    )
    if not offers:
        raise HTTPException(status.HTTP_409_CONFLICT, "This provider does not offer that service")

    latitude, longitude, town_id = data.latitude, data.longitude, None
    if data.location_source == LocationSource.MANUAL:
        town = await db.get(Town, data.town_id)
        if town is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Town not found")
        town_id = town.town_id
        if latitude is None or longitude is None:
            latitude, longitude = town.latitude, town.longitude

    duplicate = await db.scalar(
        select(ServiceRequest.request_id).where(
            ServiceRequest.customer_id == user.user_id,
            ServiceRequest.provider_id == provider.provider_id,
            ServiceRequest.category_id == category.category_id,
            ServiceRequest.status == RequestStatus.PENDING,
        )
    )
    if duplicate:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"You already have a pending request (#{duplicate}) with this provider",
        )

    req = ServiceRequest(
        customer_id=user.user_id,
        provider_id=provider.provider_id,
        category_id=category.category_id,
        town_id=town_id,
        fulfillment_mode=data.fulfillment_mode,
        location_source=data.location_source,
        latitude=latitude,
        longitude=longitude,
        address=data.address,
        is_emergency=data.is_emergency,
        description=data.description,
        status=RequestStatus.PENDING,
    )
    db.add(req)
    await db.flush()

    prefix = "EMERGENCY: " if data.is_emergency else ""
    note = add_notification(
        db,
        user_id=provider.user_id,
        type="request.created",
        message=(
            f"{prefix}New {MODE_LABELS[data.fulfillment_mode]} request for {category.name} "
            f"from {user.full_name}"
        ),
        request_id=req.request_id,
    )
    await db.commit()
    await publish_notifications([note])

    loaded = await load_request(db, req.request_id)
    return to_detail(loaded, user)  # type: ignore[arg-type]


# ---------------------------------------------------------------- listing & detail


@router.get("", response_model=Page[ServiceRequestOut])
async def list_requests(
    user: CurrentUser,
    db: DbSession,
    page: PageParams,
    status_filter: Annotated[RequestStatus | None, Query(alias="status")] = None,
    is_emergency: bool | None = None,
) -> Page[ServiceRequestOut]:
    """Customers see their requests, providers the requests sent to them, admins all."""
    stmt = select(ServiceRequest).options(*REQUEST_LOAD_OPTIONS)
    if user.role == UserRole.CUSTOMER:
        stmt = stmt.where(ServiceRequest.customer_id == user.user_id)
    elif user.role == UserRole.PROVIDER:
        provider_id = await db.scalar(
            select(ServiceProvider.provider_id).where(ServiceProvider.user_id == user.user_id)
        )
        if provider_id is None:
            return Page(items=[], total=0, limit=page.limit, offset=page.offset)
        stmt = stmt.where(ServiceRequest.provider_id == provider_id)
    if status_filter is not None:
        stmt = stmt.where(ServiceRequest.status == status_filter)
    if is_emergency is not None:
        stmt = stmt.where(ServiceRequest.is_emergency.is_(is_emergency))
    stmt = stmt.order_by(ServiceRequest.created_at.desc(), ServiceRequest.request_id.desc())

    items, total = await paginate(db, stmt, page)
    return Page(
        items=[ServiceRequestOut.model_validate(r) for r in items],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


@router.get("/{request_id}", response_model=ServiceRequestDetail)
async def get_request(request_id: int, user: CurrentUser, db: DbSession) -> ServiceRequestDetail:
    """Request details. Contact details of the other party appear once it is accepted."""
    return to_detail(await _get_visible_request(db, user, request_id), user)


# ---------------------------------------------------------------- provider actions


@router.post("/{request_id}/accept", response_model=ServiceRequestDetail)
async def accept_request(
    request_id: int, provider: CurrentProvider, db: DbSession
) -> ServiceRequestDetail:
    req = await _lock_provider_request(db, provider, request_id)
    _require_status(req, RequestStatus.PENDING)
    await _transition(
        db,
        req,
        provider,
        RequestStatus.ACCEPTED,
        note_type="request.accepted",
        message=f"{provider.business_name} accepted your request #{req.request_id}",
    )
    return await _detail_for_provider(db, request_id)


@router.post("/{request_id}/reject", response_model=ServiceRequestDetail)
async def reject_request(
    request_id: int, provider: CurrentProvider, db: DbSession, data: RejectIn | None = None
) -> ServiceRequestDetail:
    req = await _lock_provider_request(db, provider, request_id)
    _require_status(req, RequestStatus.PENDING)
    reason = data.reason if data else None
    req.rejection_reason = reason
    await _transition(
        db,
        req,
        provider,
        RequestStatus.REJECTED,
        note_type="request.rejected",
        message=f"{provider.business_name} declined your request #{req.request_id}"
        + (f": {reason}" if reason else ""),
    )
    return await _detail_for_provider(db, request_id)


@router.post("/{request_id}/complete", response_model=ServiceRequestDetail)
async def complete_request(
    request_id: int, provider: CurrentProvider, db: DbSession
) -> ServiceRequestDetail:
    req = await _lock_provider_request(db, provider, request_id)
    _require_status(req, RequestStatus.ACCEPTED)
    await _transition(
        db,
        req,
        provider,
        RequestStatus.COMPLETED,
        note_type="request.completed",
        message=f"Request #{req.request_id} is complete. Please rate {provider.business_name}.",
    )
    return await _detail_for_provider(db, request_id)


async def _detail_for_provider(db: DbSession, request_id: int) -> ServiceRequestDetail:
    req = await load_request(db, request_id)
    return to_detail(req, req.provider.user)  # type: ignore[union-attr]


# ---------------------------------------------------------------- inspection fees (UC07)


@router.post(
    "/{request_id}/inspection-fees",
    response_model=InspectionFeeOut,
    status_code=status.HTTP_201_CREATED,
)
async def add_inspection_fee(
    request_id: int, data: InspectionFeeCreate, provider: CurrentProvider, db: DbSession
) -> InspectionFee:
    """Add an inspection fee when the job is too large to finish in one day.

    The fee is recorded only; it is paid directly between customer and provider.
    """
    req = await _lock_provider_request(db, provider, request_id)
    _require_status(req, RequestStatus.ACCEPTED)
    fee = InspectionFee(
        request_id=req.request_id,
        provider_id=provider.provider_id,
        amount=data.amount,
        reason=data.reason,
        is_multi_day_job=data.is_multi_day_job,
    )
    db.add(fee)
    note = add_notification(
        db,
        user_id=req.customer_id,
        type="request.inspection_fee_added",
        message=(
            f"{provider.business_name} added an inspection fee of LKR {data.amount:,.2f} "
            f"to request #{req.request_id}: {data.reason}"
        ),
        request_id=req.request_id,
    )
    await db.commit()
    await publish_notifications([note])
    await manager.send_to_user(
        req.customer_id,
        EVENT_INSPECTION_FEE,
        InspectionFeeOut.model_validate(fee).model_dump(mode="json"),
    )
    return fee


@router.get("/{request_id}/inspection-fees", response_model=list[InspectionFeeOut])
async def list_inspection_fees(
    request_id: int, user: CurrentUser, db: DbSession
) -> list[InspectionFee]:
    req = await _get_visible_request(db, user, request_id)
    return list(req.inspection_fees)


# ---------------------------------------------------------------- rating (UC05)


@router.post("/{request_id}/review", response_model=ReviewOut, status_code=status.HTTP_201_CREATED)
async def review_request(
    request_id: int, data: ReviewCreate, user: CustomerUser, db: DbSession
) -> Review:
    """Rate a completed request (once). Updates the provider's average rating."""
    req = await _get_visible_request(db, user, request_id)
    _require_status(req, RequestStatus.COMPLETED)
    if req.review is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "You have already reviewed this request")

    review = Review(
        request_id=req.request_id,
        customer_id=user.user_id,
        provider_id=req.provider_id,
        rating=data.rating,
        comment=data.comment,
    )
    db.add(review)
    await db.flush()

    avg, count = (
        await db.execute(
            select(func.avg(Review.rating), func.count(Review.review_id)).where(
                Review.provider_id == req.provider_id
            )
        )
    ).one()
    provider = req.provider
    provider.avg_rating = Decimal(str(avg or 0)).quantize(Decimal("0.01"))
    provider.review_count = int(count)

    note = add_notification(
        db,
        user_id=provider.user_id,
        type="review.created",
        message=f"{user.full_name} rated request #{req.request_id} {data.rating}/5",
        request_id=req.request_id,
    )
    await db.commit()
    await publish_notifications([note])
    return review
