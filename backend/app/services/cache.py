import json
import logging
import os
from typing import Any, Dict

import redis.asyncio as redis

logger = logging.getLogger(__name__)

# Initialize Redis client (typically configured centrally).
redis_client = redis.Redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379/0"))

REVENUE_CACHE_TTL_SECONDS = 300


def build_revenue_cache_key(tenant_id: str, property_id: str) -> str:
    """Build a tenant-isolated Redis cache key for property revenue summaries."""
    if not tenant_id or not tenant_id.strip():
        raise ValueError("tenant_id is required to build a revenue cache key")
    if not property_id or not property_id.strip():
        raise ValueError("property_id is required to build a revenue cache key")
    return f"revenue:{tenant_id}:{property_id}"


async def get_revenue_summary(property_id: str, tenant_id: str) -> Dict[str, Any]:
    """
    Fetches revenue summary, utilizing tenant-scoped caching to improve performance.
    """
    cache_key = build_revenue_cache_key(tenant_id, property_id)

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
    result = await calculate_total_revenue(property_id, tenant_id)

    # Cache the result for 5 minutes
    try:
        await redis_client.setex(cache_key, REVENUE_CACHE_TTL_SECONDS, json.dumps(result))
    except redis.RedisError as exc:
        logger.warning("Redis write failed for key %s: %s", cache_key, exc)

    return result
