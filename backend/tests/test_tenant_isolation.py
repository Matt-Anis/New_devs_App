import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException

from app.api.v1.dashboard import get_dashboard_properties, get_dashboard_summary
from app.services.cache import build_revenue_cache_key, get_revenue_summary


class FakeRedis:
    def __init__(self):
        self.store = {}

    async def get(self, key: str):
        return self.store.get(key)

    async def setex(self, key: str, ttl: int, value: str):
        self.store[key] = value


def test_build_revenue_cache_key_scopes_by_tenant_and_property():
    key_a = build_revenue_cache_key("tenant-a", "prop-001")
    key_b = build_revenue_cache_key("tenant-b", "prop-001")

    assert key_a == "revenue:tenant-a:prop-001"
    assert key_b == "revenue:tenant-b:prop-001"
    assert key_a != key_b

    for bad_tenant, bad_prop in [("", "prop-001"), ("   ", "prop-001"), ("tenant-a", "")]:
        try:
            build_revenue_cache_key(bad_tenant, bad_prop)
            raise AssertionError("Expected ValueError for empty tenant_id or property_id")
        except ValueError:
            pass


def test_get_revenue_summary_isolates_redis_cache_between_tenants():
    fake_redis = FakeRedis()
    calc_mock = AsyncMock(
        side_effect=[
            {
                "property_id": "prop-001",
                "tenant_id": "tenant-a",
                "total": "2250.000",
                "currency": "USD",
                "count": 4,
            },
            {
                "property_id": "prop-001",
                "tenant_id": "tenant-b",
                "total": "0.00",
                "currency": "USD",
                "count": 0,
            },
        ]
    )

    with (
        patch("app.services.cache.redis_client", fake_redis),
        patch("app.services.reservations.calculate_total_revenue", calc_mock),
    ):
        res_a = asyncio.run(get_revenue_summary("prop-001", "tenant-a"))
        res_b = asyncio.run(get_revenue_summary("prop-001", "tenant-b"))
        res_a_cached = asyncio.run(get_revenue_summary("prop-001", "tenant-a"))

    assert res_a["total"] == "2250.000"
    assert res_a["count"] == 4
    assert res_b["total"] == "0.00"
    assert res_b["count"] == 0
    assert res_a_cached == res_a
    assert calc_mock.await_count == 2
    assert set(fake_redis.store.keys()) == {
        "revenue:tenant-a:prop-001",
        "revenue:tenant-b:prop-001",
    }


def test_get_revenue_summary_rejects_mismatched_tenant_in_cached_payload():
    fake_redis = FakeRedis()
    fake_redis.store["revenue:tenant-b:prop-001"] = json.dumps(
        {
            "property_id": "prop-001",
            "tenant_id": "tenant-a",
            "total": "2250.000",
            "currency": "USD",
            "count": 4,
        }
    )
    calc_mock = AsyncMock(
        return_value={
            "property_id": "prop-001",
            "tenant_id": "tenant-b",
            "total": "0.00",
            "currency": "USD",
            "count": 0,
        }
    )

    with (
        patch("app.services.cache.redis_client", fake_redis),
        patch("app.services.reservations.calculate_total_revenue", calc_mock),
    ):
        res_b = asyncio.run(get_revenue_summary("prop-001", "tenant-b"))

    assert res_b["tenant_id"] == "tenant-b"
    assert res_b["total"] == "0.00"
    assert calc_mock.await_count == 1


def test_dashboard_summary_returns_404_for_other_tenants_property():
    verify_mock = AsyncMock(return_value=False)
    summary_mock = AsyncMock()

    with (
        patch("app.api.v1.dashboard.verify_property_ownership", verify_mock),
        patch("app.api.v1.dashboard.get_revenue_summary", summary_mock),
    ):
        try:
            asyncio.run(
                get_dashboard_summary(
                    property_id="prop-002",
                    current_user=SimpleNamespace(tenant_id="tenant-b"),
                )
            )
            raise AssertionError("Expected 404 HTTPException")
        except HTTPException as exc:
            assert exc.status_code == 404

    verify_mock.assert_awaited_once_with("prop-002", "tenant-b")
    summary_mock.assert_not_called()


def test_dashboard_summary_returns_403_when_tenant_id_missing():
    try:
        asyncio.run(
            get_dashboard_summary(
                property_id="prop-001",
                current_user=SimpleNamespace(tenant_id=None),
            )
        )
        raise AssertionError("Expected 403 HTTPException")
    except HTTPException as exc:
        assert exc.status_code == 403


def test_dashboard_properties_returns_only_authenticated_tenants_properties():
    expected = [
        {"id": "prop-001", "name": "Mountain Lodge Beta", "timezone": "America/New_York"},
        {"id": "prop-004", "name": "Lakeside Cottage", "timezone": "America/New_York"},
        {"id": "prop-005", "name": "Urban Loft Modern", "timezone": "America/New_York"},
    ]
    list_mock = AsyncMock(return_value=expected)

    with patch("app.api.v1.dashboard.list_tenant_properties", list_mock):
        response = asyncio.run(
            get_dashboard_properties(current_user=SimpleNamespace(tenant_id="tenant-b"))
        )

    list_mock.assert_awaited_once_with("tenant-b")
    assert response == {"properties": expected}
