from typing import TYPE_CHECKING

from sqlalchemy import Boolean, String, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.enums import UserRole, enum_type

if TYPE_CHECKING:
    from app.models.provider import ServiceProvider


class User(TimestampMixin, Base):
    __tablename__ = "users"

    user_id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    phone: Mapped[str] = mapped_column(String(20))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[UserRole] = mapped_column(enum_type(UserRole), index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())

    provider_profile: Mapped["ServiceProvider | None"] = relationship(
        back_populates="user", uselist=False, lazy="raise"
    )
