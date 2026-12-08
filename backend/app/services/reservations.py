from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List

from sqlalchemy import text

from app.core.database_pool import db_pool


async def calculate_monthly_revenue(property_id: str, month: int, year: int, db_session=None) -> Decimal:
    """
    Calculates revenue for a specific month.
    """

    start_date = datetime(year, month, 1)
    if month < 12:
        end_date = datetime(year, month + 1, 1)
    else:
        end_date = datetime(year + 1, 1, 1)

    print(f"DEBUG: Querying revenue for {property_id} from {start_date} to {end_date}")

    # SQL Simulation (This would be executed against the actual DB)
    _query = """
        SELECT SUM(total_amount) as total
        FROM reservations
        WHERE property_id = $1
        AND tenant_id = $2
        AND check_in_date >= $3
        AND check_in_date < $4
    """

    # In production this query executes against a database session.
    # result = await db.fetch_val(_query, property_id, tenant_id, start_date, end_date)
    # return result or Decimal('0')

    return Decimal('0')  # Placeholder for now until DB connection is finalized


async def calculate_total_revenue(property_id: str, tenant_id: str) -> Dict[str, Any]:
    """
    Aggregates revenue from database for a specific property and tenant.
    """
    if db_pool.session_factory is None:
        await db_pool.initialize()

    async with db_pool.get_session() as session:
        query = text("""
            SELECT
                property_id,
                SUM(total_amount) AS total_revenue,
                COUNT(*) AS reservation_count
            FROM reservations
            WHERE property_id = :property_id AND tenant_id = :tenant_id
            GROUP BY property_id
        """)

        result = await session.execute(
            query,
            {
                "property_id": property_id,
                "tenant_id": tenant_id,
            },
        )
        row = result.fetchone()

        if row and row.total_revenue is not None:
            total_revenue = Decimal(str(row.total_revenue))
            return {
                "property_id": property_id,
                "tenant_id": tenant_id,
                "total": str(total_revenue),
                "currency": "USD",
                "count": row.reservation_count,
            }

        return {
            "property_id": property_id,
            "tenant_id": tenant_id,
            "total": "0.00",
            "currency": "USD",
            "count": 0,
        }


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
