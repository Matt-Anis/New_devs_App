import asyncio
from contextlib import asynccontextmanager
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from app.core.database_pool import DatabasePool, build_async_database_url
from app.services.reservations import calculate_total_revenue


def test_build_async_database_url_normalizes_schemes():
    assert (
        build_async_database_url("postgresql://user:pass@db:5432/propertyflow")
        == "postgresql+asyncpg://user:pass@db:5432/propertyflow"
    )
    assert (
        build_async_database_url("postgres://user:pass@db:5432/propertyflow")
        == "postgresql+asyncpg://user:pass@db:5432/propertyflow"
    )
    assert (
        build_async_database_url("postgresql+asyncpg://user:pass@db:5432/propertyflow")
        == "postgresql+asyncpg://user:pass@db:5432/propertyflow"
    )


def test_database_pool_get_session_raises_when_uninitialized():
    pool = DatabasePool()

    async def _enter():
        async with pool.get_session():
            pass

    try:
        asyncio.run(_enter())
        raise AssertionError("Expected RuntimeError for uninitialized pool")
    except RuntimeError as exc:
        assert "not initialized" in str(exc)


def test_calculate_total_revenue_returns_tenant_scoped_db_totals():
    fake_result = SimpleNamespace(
        fetchone=lambda: SimpleNamespace(
            property_id="prop-001",
            total_revenue=Decimal("2250.000"),
            reservation_count=4,
        )
    )
    fake_session = SimpleNamespace(execute=AsyncMock(return_value=fake_result))

    @asynccontextmanager
    async def _fake_get_session():
        yield fake_session

    with (
        patch("app.services.reservations.db_pool.session_factory", object()),
        patch("app.services.reservations.db_pool.get_session", _fake_get_session),
    ):
        result = asyncio.run(calculate_total_revenue("prop-001", "tenant-a"))

    assert result == {
        "property_id": "prop-001",
        "tenant_id": "tenant-a",
        "total": "2250.000",
        "currency": "USD",
        "count": 4,
    }
    _, params = fake_session.execute.call_args.args
    assert params == {"property_id": "prop-001", "tenant_id": "tenant-a"}


def test_calculate_total_revenue_returns_zero_when_no_rows_found():
    fake_result = SimpleNamespace(fetchone=lambda: None)
    fake_session = SimpleNamespace(execute=AsyncMock(return_value=fake_result))

    @asynccontextmanager
    async def _fake_get_session():
        yield fake_session

    with (
        patch("app.services.reservations.db_pool.session_factory", object()),
        patch("app.services.reservations.db_pool.get_session", _fake_get_session),
    ):
        result = asyncio.run(calculate_total_revenue("prop-001", "tenant-b"))

    assert result == {
        "property_id": "prop-001",
        "tenant_id": "tenant-b",
        "total": "0.00",
        "currency": "USD",
        "count": 0,
    }


def test_calculate_total_revenue_propagates_database_errors():
    fake_session = SimpleNamespace(
        execute=AsyncMock(side_effect=RuntimeError("database unreachable"))
    )

    @asynccontextmanager
    async def _fake_get_session():
        yield fake_session

    with (
        patch("app.services.reservations.db_pool.session_factory", object()),
        patch("app.services.reservations.db_pool.get_session", _fake_get_session),
    ):
        try:
            asyncio.run(calculate_total_revenue("prop-001", "tenant-a"))
            raise AssertionError("Expected database error to propagate")
        except RuntimeError as exc:
            assert "database unreachable" in str(exc)
