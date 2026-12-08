import json
import logging
import os
from typing import Any, Dict, Optional

import redis.asyncio as redis

logger = logging.getLogger(__name__)

# Initialize Redis client (typically configured centrally).
redis_client = redis.Redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379/0"))

REVENUE_CACHE_TTL_SECONDS = 300


def build_revenue_cache_key(
    tenant_id: str,
    property_id: str,
    year: Optional[int] = None,
    month: Optional[int] = None,
) -> str:
    """Build a tenant- and period-isolated Redis cache key for property revenue summaries."""
    if not tenant_id or not tenant_id.strip():
        raise ValueError("tenant_id is required to build a revenue cache key")
    if not property_id or not property_id.strip():
        raise ValueError("property_id is required to build a revenue cache key")
    if (year is None) != (month is None):
        raise ValueError("Both year and month must be provided together")
    if year is not None and month is not None:
        if not 1 <= month <= 12:
            raise ValueError(f"month must be between 1 and 12, got {month}")
        return f"revenue:{tenant_id}:{property_id}:{year:04d}-{month:02d}"
    return f"revenue:{tenant_id}:{property_id}"


async def get_revenue_summary(
    property_id: str,
    tenant_id: str,
    year: Optional[int] = None,
    month: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Fetches revenue summary, utilizing tenant- and period-scoped caching.
    """
    cache_key = build_revenue_cache_key(tenant_id, property_id, year=year, month=month)

    # Try to get from cache
    try:
        cached = await redis_client.get(cache_key)
        if cached:
            cached_data = json.loads(cached)
            if cached_data.get("tenant_id") == tenant_id:
                return cached_data
            logger.warning(
                "Cache tenant mismatch for key %s (expected %s, got %s); ignoring entry",
                cache_key,
                tenant_id,
                cached_data.get("tenant_id"),
            )
    except (redis.RedisError, json.JSONDecodeError) as exc:
        logger.warning("Redis read failed for key %s: %s", cache_key, exc)

    # Revenue calculation is delegated to the reservation service.
    from app.services.reservations import calculate_total_revenue

    # Calculate revenue
    if year is not None and month is not None:
        result = await calculate_total_revenue(property_id, tenant_id, year=year, month=month)
    else:
        result = await calculate_total_revenue(property_id, tenant_id)

    # Cache the result for 5 minutes
    try:
        await redis_client.setex(cache_key, REVENUE_CACHE_TTL_SECONDS, json.dumps(result))
    except redis.RedisError as exc:
        logger.warning("Redis write failed for key %s: %s", cache_key, exc)

    return result
