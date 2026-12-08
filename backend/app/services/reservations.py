from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Dict, List, Optional, Tuple, Union
from zoneinfo import ZoneInfo

from sqlalchemy import text

from app.core.database_pool import db_pool

CENT = Decimal("0.01")


def format_currency_amount(amount: Union[Decimal, str]) -> str:
    """Quantize a monetary Decimal/string to 2 decimal places using ROUND_HALF_UP."""
    value = amount if isinstance(amount, Decimal) else Decimal(str(amount))
    return f"{value.quantize(CENT, rounding=ROUND_HALF_UP):.2f}"


def get_month_bounds_in_timezone(
    year: int,
    month: int,
    timezone_name: str,
) -> Tuple[datetime, datetime]:
    """
    Compute half-open [start, end) UTC timestamps corresponding to a calendar month
    in the given IANA timezone (handling DST transitions accurately).
    """
    if not 1 <= month <= 12:
        raise ValueError(f"month must be between 1 and 12, got {month}")

    tz = ZoneInfo(timezone_name)
    start_local = datetime(year, month, 1, 0, 0, 0, tzinfo=tz)
    if month < 12:
        end_local = datetime(year, month + 1, 1, 0, 0, 0, tzinfo=tz)
    else:
        end_local = datetime(year + 1, 1, 1, 0, 0, 0, tzinfo=tz)

    return start_local.astimezone(timezone.utc), end_local.astimezone(timezone.utc)


async def _fetch_property_timezone(
    session: Any,
    property_id: str,
    tenant_id: str,
) -> str:
    query = text("""
        SELECT timezone
        FROM properties
        WHERE id = :property_id AND tenant_id = :tenant_id
        LIMIT 1
    """)
    result = await session.execute(
        query,
        {"property_id": property_id, "tenant_id": tenant_id},
    )
    row = result.fetchone()
    if row is None:
        raise LookupError(f"Property {property_id} not found for tenant {tenant_id}")
    return row.timezone or "UTC"


async def calculate_monthly_revenue(
    property_id: str,
    month: int,
    year: int,
    tenant_id: Optional[str] = None,
    db_session: Any = None,
) -> Decimal:
    """
    Calculates revenue for a specific calendar month in the property's local timezone.
    """
    if not tenant_id:
        raise ValueError("tenant_id is required to calculate monthly revenue")

    async def _run(session: Any) -> Decimal:
        property_tz = await _fetch_property_timezone(session, property_id, tenant_id)
        start_utc, end_utc = get_month_bounds_in_timezone(year, month, property_tz)

        query = text("""
            SELECT SUM(total_amount) AS total
            FROM reservations
            WHERE property_id = :property_id
              AND tenant_id = :tenant_id
              AND check_in_date >= :start_date
              AND check_in_date < :end_date
        """)
        result = await session.execute(
            query,
            {
                "property_id": property_id,
                "tenant_id": tenant_id,
                "start_date": start_utc,
                "end_date": end_utc,
            },
        )
        row = result.fetchone()
        if row and row.total is not None:
            return Decimal(str(row.total))
        return Decimal("0.00")

    if db_session is not None:
        return await _run(db_session)

    if db_pool.session_factory is None:
        await db_pool.initialize()

    async with db_pool.get_session() as session:
        return await _run(session)


async def calculate_total_revenue(
    property_id: str,
    tenant_id: str,
    year: Optional[int] = None,
    month: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Aggregates revenue from database for a specific property and tenant,
    optionally scoped to a calendar month in the property's local timezone.
    """
    if (year is None) != (month is None):
        raise ValueError("Both year and month must be provided together")

    if db_pool.session_factory is None:
        await db_pool.initialize()

    async with db_pool.get_session() as session:
        if year is not None and month is not None:
            property_tz = await _fetch_property_timezone(session, property_id, tenant_id)
            start_utc, end_utc = get_month_bounds_in_timezone(year, month, property_tz)

            query = text("""
                SELECT
                    property_id,
                    SUM(total_amount) AS total_revenue,
                    COUNT(*) AS reservation_count
                FROM reservations
                WHERE property_id = :property_id
                  AND tenant_id = :tenant_id
                  AND check_in_date >= :start_date
                  AND check_in_date < :end_date
                GROUP BY property_id
            """)
            params: Dict[str, Any] = {
                "property_id": property_id,
                "tenant_id": tenant_id,
                "start_date": start_utc,
                "end_date": end_utc,
            }
        else:
            property_tz = None
            query = text("""
                SELECT
                    property_id,
                    SUM(total_amount) AS total_revenue,
                    COUNT(*) AS reservation_count
                FROM reservations
                WHERE property_id = :property_id AND tenant_id = :tenant_id
                GROUP BY property_id
            """)
            params = {
                "property_id": property_id,
                "tenant_id": tenant_id,
            }

        result = await session.execute(query, params)
        row = result.fetchone()

        if row and row.total_revenue is not None:
            total_revenue = Decimal(str(row.total_revenue))
            summary: Dict[str, Any] = {
                "property_id": property_id,
                "tenant_id": tenant_id,
                "total": str(total_revenue),
                "currency": "USD",
                "count": row.reservation_count,
            }
        else:
            summary = {
                "property_id": property_id,
                "tenant_id": tenant_id,
                "total": "0.00",
                "currency": "USD",
                "count": 0,
            }

        if property_tz is not None:
            summary["timezone"] = property_tz
            summary["year"] = year
            summary["month"] = month

        return summary


async def list_tenant_properties(tenant_id: str) -> List[Dict[str, str]]:
    """Return all properties belonging to a specific tenant."""
    if db_pool.session_factory is None:
        await db_pool.initialize()

    async with db_pool.get_session() as session:
        query = text("""
            SELECT id, name, timezone
            FROM properties
            WHERE tenant_id = :tenant_id
            ORDER BY id
        """)
        result = await session.execute(query, {"tenant_id": tenant_id})
        return [
            {
                "id": row.id,
                "name": row.name,
                "timezone": row.timezone,
            }
            for row in result.fetchall()
        ]


async def verify_property_ownership(property_id: str, tenant_id: str) -> bool:
    """Return True if the property exists and belongs to the given tenant."""
    if db_pool.session_factory is None:
        await db_pool.initialize()

    async with db_pool.get_session() as session:
        query = text("""
            SELECT 1
            FROM properties
            WHERE id = :property_id AND tenant_id = :tenant_id
            LIMIT 1
        """)
        result = await session.execute(
            query,
            {"property_id": property_id, "tenant_id": tenant_id},
        )
        return result.fetchone() is not None
