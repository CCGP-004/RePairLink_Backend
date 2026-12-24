from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, EmailStr, Field, field_validator

from app.core.security import BCRYPT_MAX_BYTES
from app.models.enums import UserRole
from app.schemas.common import ORMModel


def _check_password(value: str) -> str:
    if len(value.encode("utf-8")) > BCRYPT_MAX_BYTES:
        raise ValueError(f"password must be at most {BCRYPT_MAX_BYTES} bytes")
    if not any(c.isalpha() for c in value) or not any(c.isdigit() for c in value):
        raise ValueError("password must contain at least one letter and one digit")
    return value


Password = Annotated[str, Field(min_length=8, max_length=72), AfterValidator(_check_password)]
FullName = Annotated[str, Field(min_length=2, max_length=120)]
Phone = Annotated[str, Field(min_length=7, max_length=20, pattern=r"^\+?[0-9 \-]{7,20}$")]


class UserRegister(BaseModel):
    full_name: FullName
    email: EmailStr
    phone: Phone
    password: Password
    # Admin accounts cannot self-register; create them with `python -m app.scripts.create_admin`.
    role: Literal[UserRole.CUSTOMER, UserRole.PROVIDER] = UserRole.CUSTOMER

    @field_validator("email")
    @classmethod
    def _lower_email(cls, value: str) -> str:
        return value.lower()

    @field_validator("full_name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        return value.strip()


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserOut(ORMModel):
    user_id: int
    full_name: str
    email: EmailStr
    phone: str
    role: UserRole
    is_active: bool
    created_at: datetime


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class UserUpdate(BaseModel):
    full_name: FullName | None = None
    phone: Phone | None = None


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: Password


class PersonBrief(ORMModel):
    user_id: int
    full_name: str


class ContactOut(ORMModel):
    """Shared between customer and provider only once a request is accepted."""

    full_name: str
    phone: str
    email: EmailStr
