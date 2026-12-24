from fastapi import APIRouter, HTTPException, status

from app.api.deps import CurrentUser, DbSession
from app.core.security import hash_password_async, verify_password_async
from app.models import User
from app.schemas.common import Message
from app.schemas.user import PasswordChange, UserOut, UserUpdate

router = APIRouter(prefix="/users", tags=["Users"])


@router.patch("/me", response_model=UserOut)
async def update_me(data: UserUpdate, user: CurrentUser, db: DbSession) -> User:
    for field, value in data.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(user, field, value)
    await db.commit()
    return user


@router.post("/me/change-password", response_model=Message)
async def change_password(data: PasswordChange, user: CurrentUser, db: DbSession) -> Message:
    if not await verify_password_async(data.current_password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is incorrect")
    user.password_hash = await hash_password_async(data.new_password)
    await db.commit()
    return Message(detail="Password changed")
