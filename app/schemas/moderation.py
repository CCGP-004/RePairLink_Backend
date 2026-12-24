from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import InquiryStatus, ReportStatus
from app.schemas.common import ORMModel


class ReportCreate(BaseModel):
    provider_id: int
    request_id: int | None = None
    reason: str = Field(min_length=10, max_length=2000)


class ReportUpdate(BaseModel):
    status: ReportStatus
    resolution_note: str | None = Field(default=None, max_length=2000)


class ReportOut(ORMModel):
    report_id: int
    request_id: int | None
    reporter_id: int
    provider_id: int
    handled_by: int | None
    reason: str
    status: ReportStatus
    resolution_note: str | None
    created_at: datetime
    updated_at: datetime


class InquiryCreate(BaseModel):
    subject: str = Field(min_length=3, max_length=200)
    message: str = Field(min_length=10, max_length=5000)


class InquiryUpdate(BaseModel):
    status: InquiryStatus | None = None
    admin_response: str | None = Field(default=None, max_length=5000)


class InquiryOut(ORMModel):
    inquiry_id: int
    user_id: int
    handled_by: int | None
    subject: str
    message: str
    status: InquiryStatus
    admin_response: str | None
    created_at: datetime
    updated_at: datetime


class AdminLogOut(ORMModel):
    log_id: int
    admin_id: int | None
    action: str
    target_type: str
    target_id: int
    details: str | None
    created_at: datetime


class UserStatusUpdate(BaseModel):
    is_active: bool


class ProviderVerificationUpdate(BaseModel):
    is_verified: bool


class AdminStats(BaseModel):
    users_by_role: dict[str, int]
    requests_by_status: dict[str, int]
    providers_pending_verification: int
    open_reports: int
    open_inquiries: int
    emergency_requests_pending: int
