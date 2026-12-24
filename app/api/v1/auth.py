from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession
from app.core.security import (
    create_access_token,
    hash_password,
    hash_password_async,
    verify_password_async,
)
from app.models import User
from app.schemas.user import LoginRequest, TokenOut, UserOut, UserRegister

router = APIRouter(prefix="/auth", tags=["Auth"])

# Hash used to spend the same time on unknown emails, so login timing does not
# reveal which email addresses are registered.
_DUMMY_HASH = hash_password("dummy-password-1")


async def _authenticate(db: DbSession, email: str, password: str) -> User:
    user = await db.scalar(select(User).where(User.email == email.lower()))
    if user is None:
        await verify_password_async(password, _DUMMY_HASH)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    if not await verify_password_async(password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account has been deactivated")
    return user


def _token_response(user: User) -> TokenOut:
    token, expires_in = create_access_token(user.user_id, user.role.value)
    return TokenOut(access_token=token, expires_in=expires_in, user=UserOut.model_validate(user))


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def register(data: UserRegister, db: DbSession) -> User:
    """Register as a customer or a service provider."""
    if await db.scalar(select(User.user_id).where(User.email == data.email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")
    user = User(
        full_name=data.full_name,
        email=data.email,
        phone=data.phone,
        password_hash=await hash_password_async(data.password),
        role=data.role,
    )
    db.add(user)
    await db.commit()
    return user


@router.post("/login", response_model=TokenOut)
async def login(data: LoginRequest, db: DbSession) -> TokenOut:
    """JSON login used by the Angular frontend."""
    user = await _authenticate(db, data.email, data.password)
    return _token_response(user)


@router.post("/token", response_model=TokenOut, include_in_schema=True)
async def login_form(
    form: Annotated[OAuth2PasswordRequestForm, Depends()], db: DbSession
) -> TokenOut:
    """OAuth2 form login (used by the Swagger UI "Authorize" button). username = email."""
    user = await _authenticate(db, form.username, form.password)
    return _token_response(user)


@router.get("/me", response_model=UserOut)
async def me(user: CurrentUser) -> User:
    return user
