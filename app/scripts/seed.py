"""Insert reference data (towns and service categories). Safe to run more than once.

python -m app.scripts.seed
"""

import asyncio

from sqlalchemy import select

from app.db.session import SessionLocal, engine
from app.models import ServiceCategory, Town
from app.scripts.seed_data import CATEGORIES, TOWNS


async def seed() -> tuple[int, int]:
    async with SessionLocal() as db:
        existing_towns = set((await db.scalars(select(Town.name))).all())
        new_towns = [
            Town(name=name, latitude=lat, longitude=lng)
            for name, lat, lng in TOWNS
            if name not in existing_towns
        ]
        existing_categories = set((await db.scalars(select(ServiceCategory.name))).all())
        new_categories = [
            ServiceCategory(name=name, description=description)
            for name, description in CATEGORIES
            if name not in existing_categories
        ]
        db.add_all([*new_towns, *new_categories])
        await db.commit()
        return len(new_towns), len(new_categories)


async def main() -> None:
    towns, categories = await seed()
    await engine.dispose()
    print(f"Seeded {towns} towns and {categories} categories.")


if __name__ == "__main__":
    asyncio.run(main())
