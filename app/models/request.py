from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin, TimestampMixin
from app.models.enums import FulfillmentMode, LocationSource, RequestStatus, enum_type

if TYPE_CHECKING:
    from app.models.category import ServiceCategory
    from app.models.location import Town
    from app.models.provider import ServiceProvider
    from app.models.user import User


class ServiceRequest(TimestampMixin, Base):
    __tablename__ = "service_requests"

    request_id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE"), index=True
    )
    provider_id: Mapped[int] = mapped_column(
        ForeignKey("service_providers.provider_id", ondelete="CASCADE"), index=True
    )
    category_id: Mapped[int] = mapped_column(
        ForeignKey("service_categories.category_id", ondelete="RESTRICT")
    )
    # Set when the customer picked a town manually (location_source = manual).
    town_id: Mapped[int | None] = mapped_column(ForeignKey("towns.town_id", ondelete="SET NULL"))
    fulfillment_mode: Mapped[FulfillmentMode] = mapped_column(enum_type(FulfillmentMode))
    location_source: Mapped[LocationSource] = mapped_column(enum_type(LocationSource))
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    address: Mapped[str | None] = mapped_column(String(255))
    is_emergency: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[RequestStatus] = mapped_column(
        enum_type(RequestStatus), default=RequestStatus.PENDING, index=True
    )
    rejection_reason: Mapped[str | None] = mapped_column(String(500))

    customer: Mapped["User"] = relationship(foreign_keys=[customer_id], lazy="raise")
    provider: Mapped["ServiceProvider"] = relationship(lazy="raise")
    category: Mapped["ServiceCategory"] = relationship(lazy="raise")
    town: Mapped["Town | None"] = relationship(lazy="raise")
    inspection_fees: Mapped[list["InspectionFee"]] = relationship(
        back_populates="request",
        cascade="all, delete-orphan",
        order_by="InspectionFee.fee_id",
        lazy="raise",
    )
    review: Mapped["Review | None"] = relationship(
        back_populates="request", uselist=False, lazy="raise"
    )


class InspectionFee(CreatedAtMixin, Base):
    """Fee a provider adds when a job is too large to finish in one day (travel and other costs).

    Recorded only: payment happens directly between customer and provider.
    """

    __tablename__ = "inspection_fees"
    __table_args__ = (CheckConstraint("amount > 0", name="amount_positive"),)

    fee_id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(
        ForeignKey("service_requests.request_id", ondelete="CASCADE"), index=True
    )
    provider_id: Mapped[int] = mapped_column(
        ForeignKey("service_providers.provider_id", ondelete="CASCADE")
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    reason: Mapped[str] = mapped_column(String(500))
    is_multi_day_job: Mapped[bool] = mapped_column(Boolean, default=True)

    request: Mapped["ServiceRequest"] = relationship(back_populates="inspection_fees", lazy="raise")


class Review(CreatedAtMixin, Base):
    __tablename__ = "reviews"
    __table_args__ = (CheckConstraint("rating BETWEEN 1 AND 5", name="rating_range"),)

    review_id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(
        ForeignKey("service_requests.request_id", ondelete="CASCADE"), unique=True
    )
    customer_id: Mapped[int] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"))
    provider_id: Mapped[int] = mapped_column(
        ForeignKey("service_providers.provider_id", ondelete="CASCADE"), index=True
    )
    rating: Mapped[int] = mapped_column(Integer)
    comment: Mapped[str | None] = mapped_column(Text)

    request: Mapped["ServiceRequest"] = relationship(back_populates="review", lazy="raise")
    customer: Mapped["User"] = relationship(lazy="raise")
