from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, TimestampMixin
from app.models.enums import InquiryStatus, ReportStatus, enum_type


class Report(TimestampMixin, Base):
    """A customer's report about an unprofessional provider, handled by an admin."""

    __tablename__ = "reports"

    report_id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int | None] = mapped_column(
        ForeignKey("service_requests.request_id", ondelete="SET NULL")
    )
    reporter_id: Mapped[int] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE"), index=True
    )
    provider_id: Mapped[int] = mapped_column(
        ForeignKey("service_providers.provider_id", ondelete="CASCADE"), index=True
    )
    handled_by: Mapped[int | None] = mapped_column(ForeignKey("users.user_id", ondelete="SET NULL"))
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[ReportStatus] = mapped_column(
        enum_type(ReportStatus), default=ReportStatus.OPEN, index=True
    )
    resolution_note: Mapped[str | None] = mapped_column(Text)


class Inquiry(TimestampMixin, Base):
    """A question / support ticket sent to the platform admins."""

    __tablename__ = "inquiries"

    inquiry_id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE"), index=True
    )
    handled_by: Mapped[int | None] = mapped_column(ForeignKey("users.user_id", ondelete="SET NULL"))
    subject: Mapped[str] = mapped_column(String(200))
    message: Mapped[str] = mapped_column(Text)
    status: Mapped[InquiryStatus] = mapped_column(
        enum_type(InquiryStatus), default=InquiryStatus.OPEN, index=True
    )
    admin_response: Mapped[str | None] = mapped_column(Text)


class AdminLog(CreatedAtMixin, Base):
    """Audit trail of admin actions."""

    __tablename__ = "admin_logs"

    log_id: Mapped[int] = mapped_column(primary_key=True)
    admin_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.user_id", ondelete="SET NULL"), index=True
    )
    action: Mapped[str] = mapped_column(String(100))
    target_type: Mapped[str] = mapped_column(String(50))
    target_id: Mapped[int] = mapped_column(Integer)
    details: Mapped[str | None] = mapped_column(Text)
