from fastapi import APIRouter, status
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession, PageParams
from app.api.pagination import paginate
from app.models import Inquiry
from app.schemas.common import Page
from app.schemas.moderation import InquiryCreate, InquiryOut

router = APIRouter(prefix="/inquiries", tags=["Inquiries"])


@router.post("", response_model=InquiryOut, status_code=status.HTTP_201_CREATED)
async def create_inquiry(data: InquiryCreate, user: CurrentUser, db: DbSession) -> Inquiry:
    """Send a question or support request to the platform admins."""
    inquiry = Inquiry(user_id=user.user_id, subject=data.subject, message=data.message)
    db.add(inquiry)
    await db.commit()
    return inquiry


@router.get("/mine", response_model=Page[InquiryOut])
async def my_inquiries(user: CurrentUser, db: DbSession, page: PageParams) -> Page[InquiryOut]:
    stmt = (
        select(Inquiry)
        .where(Inquiry.user_id == user.user_id)
        .order_by(Inquiry.created_at.desc(), Inquiry.inquiry_id.desc())
    )
    items, total = await paginate(db, stmt, page)
    return Page(
        items=[InquiryOut.model_validate(i) for i in items],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )
