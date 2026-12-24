"""Create an administrator account (admins cannot self-register through the API).

    python -m app.scripts.create_admin --email admin@example.com --name "Admin" --phone 0771234567

The password is prompted for (not echoed). Set ADMIN_PASSWORD to run it non-interactively.
"""

import argparse
import asyncio
import getpass
import os
import sys

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import select

from app.core.security import hash_password
from app.db.session import SessionLocal, engine
from app.models import User
from app.models.enums import UserRole
from app.schemas.user import Password


async def create_admin(email: str, name: str, phone: str, password: str) -> str:
    async with SessionLocal() as db:
        existing = await db.scalar(select(User).where(User.email == email.lower()))
        if existing is not None:
            if existing.role == UserRole.ADMIN:
                return f"Admin {email} already exists."
            raise SystemExit(f"{email} is already registered as a {existing.role.value}.")
        db.add(
            User(
                full_name=name,
                email=email.lower(),
                phone=phone,
                password_hash=hash_password(password),
                role=UserRole.ADMIN,
            )
        )
        await db.commit()
        return f"Admin {email} created."


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a RePairLink admin account")
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--phone", required=True)
    args = parser.parse_args()

    password = os.environ.get("ADMIN_PASSWORD") or getpass.getpass("Admin password: ")
    try:
        TypeAdapter(Password).validate_python(password)
    except ValidationError as exc:
        sys.exit(f"Invalid password: {exc.errors()[0]['msg']}")

    async def run() -> None:
        print(await create_admin(args.email, args.name, args.phone, password))
        await engine.dispose()

    asyncio.run(run())


if __name__ == "__main__":
    main()
