"""Test setup: each test gets a fresh SQLite database file (no PostgreSQL needed)."""

import asyncio
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import bcrypt
import pytest
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

import app.models  # noqa: F401
from app.core.config import settings
from app.db.base import Base
from app.db.session import get_db, get_session_factory
from app.main import app as fastapi_app
from app.models import ServiceCategory, Town
from app.scripts.seed_data import CATEGORIES, TOWNS
from app.services.ws_manager import manager

_real_gensalt = bcrypt.gensalt


@pytest.fixture(autouse=True)
def fast_bcrypt(monkeypatch: pytest.MonkeyPatch) -> None:
    """Use the cheapest bcrypt cost in tests (production keeps the secure default)."""
    monkeypatch.setattr(bcrypt, "gensalt", lambda rounds=4, prefix=b"2b": _real_gensalt(4, prefix))


@pytest.fixture(autouse=True)
def default_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "REQUIRE_PROVIDER_VERIFICATION", True)
    monkeypatch.setattr(settings, "DEFAULT_SEARCH_RADIUS_KM", 15.0)
    monkeypatch.setattr(settings, "MAX_SEARCH_RADIUS_KM", 100.0)


async def _build_database(path: Path) -> async_sessionmaker[AsyncSession]:
    engine = create_async_engine(f"sqlite+aiosqlite:///{path.as_posix()}", poolclass=NullPool)

    @event.listens_for(engine.sync_engine, "connect")
    def _enable_foreign_keys(dbapi_conn, _record) -> None:  # type: ignore[no-untyped-def]
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    async with factory() as db:
        db.add_all(Town(name=n, latitude=lat, longitude=lng) for n, lat, lng in TOWNS)
        db.add_all(ServiceCategory(name=n, description=d) for n, d in CATEGORIES)
        await db.commit()
    return factory


def _install_overrides(factory: async_sessionmaker[AsyncSession]) -> None:
    async def _get_db() -> AsyncIterator[AsyncSession]:
        async with factory() as session:
            yield session

    fastapi_app.dependency_overrides[get_db] = _get_db
    fastapi_app.dependency_overrides[get_session_factory] = lambda: factory


@pytest.fixture
async def session_factory(tmp_path: Path) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    factory = await _build_database(tmp_path / "test.db")
    yield factory
    await factory.kw["bind"].dispose()


@pytest.fixture
async def client(session_factory: async_sessionmaker[AsyncSession]) -> AsyncIterator[AsyncClient]:
    _install_overrides(session_factory)
    transport = ASGITransport(app=fastapi_app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    fastapi_app.dependency_overrides.clear()


@pytest.fixture
def sync_client(tmp_path: Path) -> Iterator[TestClient]:
    """Synchronous client (needed for WebSocket tests)."""
    factory = asyncio.run(_build_database(tmp_path / "ws.db"))
    _install_overrides(factory)
    with TestClient(fastapi_app) as tc:
        yield tc
    fastapi_app.dependency_overrides.clear()
    manager._connections.clear()
