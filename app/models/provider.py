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
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.enums import ProviderType, enum_type

if TYPE_CHECKING:
    from app.models.category import ServiceCategory
    from app.models.location import Town
    from app.models.user import User


class ServiceProvider(TimestampMixin, Base):
    __tablename__ = "service_providers"

    provider_id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE"), unique=True
    )
    town_id: Mapped[int | None] = mapped_column(
        ForeignKey("towns.town_id", ondelete="SET NULL"), index=True
    )
    business_name: Mapped[str] = mapped_column(String(150))
    provider_type: Mapped[ProviderType] = mapped_column(enum_type(ProviderType))
    description: Mapped[str | None] = mapped_column(Text)
    address: Mapped[str | None] = mapped_column(String(255))
    supports_home_visit: Mapped[bool] = mapped_column(Boolean, default=True)
    supports_shop_visit: Mapped[bool] = mapped_column(Boolean, default=False)
    latitude: Mapped[float | None] = mapped_column(Float, index=True)
    longitude: Mapped[float | None] = mapped_column(Float, index=True)
    avg_rating: Mapped[Decimal] = mapped_column(
        Numeric(3, 2), default=Decimal("0"), server_default="0"
    )
    review_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())

    user: Mapped["User"] = relationship(back_populates="provider_profile", lazy="raise")
    town: Mapped["Town | None"] = relationship(lazy="raise")
    services: Mapped[list["ProviderService"]] = relationship(
        back_populates="provider", cascade="all, delete-orphan", lazy="raise"
    )


class ProviderService(Base):
    """A category a provider offers, with its price range."""

    __tablename__ = "provider_services"
    __table_args__ = (
        UniqueConstraint("provider_id", "category_id", name="uq_provider_service"),
        CheckConstraint("price_min >= 0", name="price_min_non_negative"),
        CheckConstraint("price_max >= price_min", name="price_range_valid"),
    )

    provider_service_id: Mapped[int] = mapped_column(primary_key=True)
    provider_id: Mapped[int] = mapped_column(
        ForeignKey("service_providers.provider_id", ondelete="CASCADE"), index=True
    )
    category_id: Mapped[int] = mapped_column(
        ForeignKey("service_categories.category_id", ondelete="RESTRICT"), index=True
    )
    price_min: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    price_max: Mapped[Decimal] = mapped_column(Numeric(10, 2))

    provider: Mapped["ServiceProvider"] = relationship(back_populates="services", lazy="raise")
    category: Mapped["ServiceCategory"] = relationship(lazy="raise")
