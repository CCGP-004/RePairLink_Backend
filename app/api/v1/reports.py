from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.api.deps import CurrentUser, CustomerUser, DbSession, PageParams
from app.api.pagination import paginate
from app.models import Report, ServiceProvider, ServiceRequest
from app.schemas.common import Page
from app.schemas.moderation import ReportCreate, ReportOut

router = APIRouter(prefix="/reports", tags=["Reports"])


@router.post("", response_model=ReportOut, status_code=status.HTTP_201_CREATED)
async def create_report(data: ReportCreate, user: CustomerUser, db: DbSession) -> Report:
    """Report an unprofessional provider (UC05). Admins review it from the admin portal."""
    if await db.get(ServiceProvider, data.provider_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Provider not found")
    if data.request_id is not None:
        req = await db.get(ServiceRequest, data.request_id)
        if req is None or req.customer_id != user.user_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found")
        if req.provider_id != data.provider_id:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "That request was not handled by this provider",
            )
    report = Report(
        reporter_id=user.user_id,
        provider_id=data.provider_id,
        request_id=data.request_id,
        reason=data.reason,
    )
    db.add(report)
    await db.commit()
    return report


@router.get("/mine", response_model=Page[ReportOut])
async def my_reports(user: CurrentUser, db: DbSession, page: PageParams) -> Page[ReportOut]:
    stmt = (
        select(Report)
        .where(Report.reporter_id == user.user_id)
        .order_by(Report.created_at.desc(), Report.report_id.desc())
    )
    items, total = await paginate(db, stmt, page)
    return Page(
        items=[ReportOut.model_validate(r) for r in items],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )
