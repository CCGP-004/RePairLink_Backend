"""Admin portal (UC06): users, provider verification, reports, inquiries, audit log, stats."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, or_, select

from app.api.deps import AdminUser, DbSession, PageParams
from app.api.pagination import paginate
from app.api.v1.providers import PROVIDER_LOAD_OPTIONS, load_provider
from app.models import AdminLog, Inquiry, Report, ServiceProvider, ServiceRequest, User
from app.models.enums import InquiryStatus, ReportStatus, RequestStatus, UserRole
from app.schemas.common import Page
from app.schemas.moderation import (
    AdminLogOut,
    AdminStats,
    InquiryOut,
    InquiryUpdate,
    ProviderVerificationUpdate,
    ReportOut,
    ReportUpdate,
    UserStatusUpdate,
)
from app.schemas.provider import ProviderOut
from app.schemas.user import UserOut
from app.services.audit import log_admin_action
from app.services.notifications import add_notification, publish_notifications
from app.services.text import escape_like
from app.services.ws_manager import manager

router = APIRouter(prefix="/admin", tags=["Admin"])


def _page[T](items: list[T], total: int, page: PageParams) -> Page[T]:
    return Page(items=items, total=total, limit=page.limit, offset=page.offset)


# ---------------------------------------------------------------- dashboard


@router.get("/stats", response_model=AdminStats)
async def stats(admin: AdminUser, db: DbSession) -> AdminStats:
    users_by_role = {r.value: 0 for r in UserRole}
    for role, count in (
        await db.execute(select(User.role, func.count()).group_by(User.role))
    ).all():
        users_by_role[role.value] = count

    requests_by_status = {s.value: 0 for s in RequestStatus}
    rows = await db.execute(
        select(ServiceRequest.status, func.count()).group_by(ServiceRequest.status)
    )
    for req_status, count in rows.all():
        requests_by_status[req_status.value] = count

    async def count(stmt) -> int:  # type: ignore[no-untyped-def]
        return int(await db.scalar(stmt) or 0)

    return AdminStats(
        users_by_role=users_by_role,
        requests_by_status=requests_by_status,
        providers_pending_verification=await count(
            select(func.count()).where(ServiceProvider.is_verified.is_(False))
        ),
        open_reports=await count(
            select(func.count()).where(
                Report.status.in_([ReportStatus.OPEN, ReportStatus.UNDER_REVIEW])
            )
        ),
        open_inquiries=await count(
            select(func.count()).where(
                Inquiry.status.in_([InquiryStatus.OPEN, InquiryStatus.IN_PROGRESS])
            )
        ),
        emergency_requests_pending=await count(
            select(func.count()).where(
                ServiceRequest.is_emergency.is_(True),
                ServiceRequest.status == RequestStatus.PENDING,
            )
        ),
    )


# ---------------------------------------------------------------- users


@router.get("/users", response_model=Page[UserOut])
async def list_users(
    admin: AdminUser,
    db: DbSession,
    page: PageParams,
    role: UserRole | None = None,
    is_active: bool | None = None,
    q: Annotated[str | None, Query(max_length=100, description="Name or email")] = None,
) -> Page[UserOut]:
    stmt = select(User)
    if role is not None:
        stmt = stmt.where(User.role == role)
    if is_active is not None:
        stmt = stmt.where(User.is_active.is_(is_active))
    if q:
        pattern = f"%{escape_like(q.strip())}%"
        stmt = stmt.where(
            or_(User.full_name.ilike(pattern, escape="\\"), User.email.ilike(pattern, escape="\\"))
        )
    items, total = await paginate(db, stmt.order_by(User.user_id), page)
    return _page([UserOut.model_validate(u) for u in items], total, page)


@router.patch("/users/{user_id}/status", response_model=UserOut)
async def set_user_status(
    user_id: int, data: UserStatusUpdate, admin: AdminUser, db: DbSession
) -> User:
    """Activate or deactivate an account. Deactivated users cannot log in."""
    if user_id == admin.user_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot change your own status")
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    user.is_active = data.is_active
    log_admin_action(
        db,
        admin,
        action="user.activate" if data.is_active else "user.deactivate",
        target_type="user",
        target_id=user_id,
    )
    await db.commit()
    if not data.is_active:
        await manager.close_user(user_id)
    return user


# ---------------------------------------------------------------- providers


@router.get("/providers", response_model=Page[ProviderOut])
async def list_providers(
    admin: AdminUser, db: DbSession, page: PageParams, is_verified: bool | None = None
) -> Page[ProviderOut]:
    stmt = select(ServiceProvider).options(*PROVIDER_LOAD_OPTIONS)
    if is_verified is not None:
        stmt = stmt.where(ServiceProvider.is_verified.is_(is_verified))
    items, total = await paginate(db, stmt.order_by(ServiceProvider.provider_id), page)
    return _page([ProviderOut.model_validate(p) for p in items], total, page)


@router.patch("/providers/{provider_id}/verification", response_model=ProviderOut)
async def set_provider_verification(
    provider_id: int, data: ProviderVerificationUpdate, admin: AdminUser, db: DbSession
) -> ServiceProvider:
    provider = await db.get(ServiceProvider, provider_id)
    if provider is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Provider not found")
    provider.is_verified = data.is_verified
    log_admin_action(
        db,
        admin,
        action="provider.verify" if data.is_verified else "provider.unverify",
        target_type="provider",
        target_id=provider_id,
    )
    note = add_notification(
        db,
        user_id=provider.user_id,
        type="provider.verification",
        message="Your provider profile has been verified"
        if data.is_verified
        else "Your provider verification was removed. Contact support for details.",
    )
    await db.commit()
    await publish_notifications([note])
    return await load_provider(db, provider_id)  # type: ignore[return-value]


# ---------------------------------------------------------------- reports


@router.get("/reports", response_model=Page[ReportOut])
async def list_reports(
    admin: AdminUser,
    db: DbSession,
    page: PageParams,
    status_filter: Annotated[ReportStatus | None, Query(alias="status")] = None,
    provider_id: int | None = None,
) -> Page[ReportOut]:
    stmt = select(Report)
    if status_filter is not None:
        stmt = stmt.where(Report.status == status_filter)
    if provider_id is not None:
        stmt = stmt.where(Report.provider_id == provider_id)
    stmt = stmt.order_by(Report.created_at.desc(), Report.report_id.desc())
    items, total = await paginate(db, stmt, page)
    return _page([ReportOut.model_validate(r) for r in items], total, page)


@router.patch("/reports/{report_id}", response_model=ReportOut)
async def handle_report(
    report_id: int, data: ReportUpdate, admin: AdminUser, db: DbSession
) -> Report:
    report = await db.get(Report, report_id)
    if report is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Report not found")
    report.status = data.status
    if data.resolution_note is not None:
        report.resolution_note = data.resolution_note
    report.handled_by = admin.user_id
    log_admin_action(
        db,
        admin,
        action=f"report.{data.status.value}",
        target_type="report",
        target_id=report_id,
        details=data.resolution_note,
    )
    notes = []
    if data.status in (ReportStatus.RESOLVED, ReportStatus.DISMISSED):
        notes.append(
            add_notification(
                db,
                user_id=report.reporter_id,
                type="report.updated",
                message=f"Your report #{report_id} was {data.status.value}",
            )
        )
    await db.commit()
    await publish_notifications(notes)
    return report


# ---------------------------------------------------------------- inquiries


@router.get("/inquiries", response_model=Page[InquiryOut])
async def list_inquiries(
    admin: AdminUser,
    db: DbSession,
    page: PageParams,
    status_filter: Annotated[InquiryStatus | None, Query(alias="status")] = None,
) -> Page[InquiryOut]:
    stmt = select(Inquiry)
    if status_filter is not None:
        stmt = stmt.where(Inquiry.status == status_filter)
    stmt = stmt.order_by(Inquiry.created_at.desc(), Inquiry.inquiry_id.desc())
    items, total = await paginate(db, stmt, page)
    return _page([InquiryOut.model_validate(i) for i in items], total, page)


@router.patch("/inquiries/{inquiry_id}", response_model=InquiryOut)
async def handle_inquiry(
    inquiry_id: int, data: InquiryUpdate, admin: AdminUser, db: DbSession
) -> Inquiry:
    inquiry = await db.get(Inquiry, inquiry_id)
    if inquiry is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Inquiry not found")
    if data.status is None and data.admin_response is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Nothing to update")
    if data.status is not None:
        inquiry.status = data.status
    if data.admin_response is not None:
        inquiry.admin_response = data.admin_response
    inquiry.handled_by = admin.user_id
    log_admin_action(
        db, admin, action="inquiry.update", target_type="inquiry", target_id=inquiry_id
    )
    note = add_notification(
        db,
        user_id=inquiry.user_id,
        type="inquiry.updated",
        message=f'Your inquiry "{inquiry.subject}" was updated ({inquiry.status.value})',
    )
    await db.commit()
    await publish_notifications([note])
    return inquiry


# ---------------------------------------------------------------- audit log


@router.get("/logs", response_model=Page[AdminLogOut])
async def list_logs(
    admin: AdminUser,
    db: DbSession,
    page: PageParams,
    target_type: str | None = None,
) -> Page[AdminLogOut]:
    stmt = select(AdminLog)
    if target_type:
        stmt = stmt.where(AdminLog.target_type == target_type)
    stmt = stmt.order_by(AdminLog.created_at.desc(), AdminLog.log_id.desc())
    items, total = await paginate(db, stmt, page)
    return _page([AdminLogOut.model_validate(entry) for entry in items], total, page)
