import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException

from app.api.v1.dashboard import get_dashboard_summary
from app.services.cache import build_revenue_cache_key
from app.services.reservations import (
    calculate_monthly_revenue,
    get_month_bounds_in_timezone,
)


def test_month_bounds_europe_paris_march_2024_includes_leap_day_utc_booking():
    start_utc, end_utc = get_month_bounds_in_timezone(2024, 3, "Europe/Paris")

    # Europe/Paris is UTC+1 on March 1 and switches to UTC+2 (CEST) on March 31
    assert start_utc == datetime(2024, 2, 29, 23, 0, 0, tzinfo=timezone.utc)
    assert end_utc == datetime(2024, 3, 31, 22, 0, 0, tzinfo=timezone.utc)

    # res-tz-1: 2024-02-29 23:30:00+00 is 2024-03-01 00:30:00+01 in Paris (March!)
    res_tz_1 = datetime(2024, 2, 29, 23, 30, 0, tzinfo=timezone.utc)
    assert start_utc <= res_tz_1 < end_utc

    feb_start, feb_end = get_month_bounds_in_timezone(2024, 2, "Europe/Paris")
    assert not (feb_start <= res_tz_1 < feb_end)


def test_month_bounds_america_new_york_march_2024_handles_dst():
    start_utc, end_utc = get_month_bounds_in_timezone(2024, 3, "America/New_York")

    # America/New_York is UTC-5 on March 1 (EST) and UTC-4 on April 1 (EDT)
    assert start_utc == datetime(2024, 3, 1, 5, 0, 0, tzinfo=timezone.utc)
    assert end_utc == datetime(2024, 4, 1, 4, 0, 0, tzinfo=timezone.utc)

    # 2024-03-01 02:00 UTC is 2024-02-29 21:00 EST -> belongs in February, not March
    late_feb_ny = datetime(2024, 3, 1, 2, 0, 0, tzinfo=timezone.utc)
    assert not (start_utc <= late_feb_ny < end_utc)

    feb_start, feb_end = get_month_bounds_in_timezone(2024, 2, "America/New_York")
    assert feb_start <= late_feb_ny < feb_end


def test_month_bounds_december_rollover_and_validation():
    start_utc, end_utc = get_month_bounds_in_timezone(2024, 12, "Europe/Paris")
    assert start_utc == datetime(2024, 11, 30, 23, 0, 0, tzinfo=timezone.utc)
    assert end_utc == datetime(2024, 12, 31, 23, 0, 0, tzinfo=timezone.utc)

    for invalid_month in (0, 13, -1):
        try:
            get_month_bounds_in_timezone(2024, invalid_month, "UTC")
            raise AssertionError(f"Expected ValueError for month={invalid_month}")
        except ValueError:
            pass


def test_calculate_monthly_revenue_uses_property_timezone_and_tenant_scope():
    tz_result = SimpleNamespace(fetchone=lambda: SimpleNamespace(timezone="Europe/Paris"))
    sum_result = SimpleNamespace(fetchone=lambda: SimpleNamespace(total=Decimal("2250.000")))
    fake_session = SimpleNamespace(execute=AsyncMock(side_effect=[tz_result, sum_result]))

    @asynccontextmanager
    async def _fake_get_session():
        yield fake_session

    with (
        patch("app.services.reservations.db_pool.session_factory", object()),
        patch("app.services.reservations.db_pool.get_session", _fake_get_session),
    ):
        total = asyncio.run(
            calculate_monthly_revenue("prop-001", month=3, year=2024, tenant_id="tenant-a")
        )

    assert total == Decimal("2250.000")
    assert fake_session.execute.await_count == 2
    _, sum_params = fake_session.execute.call_args_list[1].args
    assert sum_params == {
        "property_id": "prop-001",
        "tenant_id": "tenant-a",
        "start_date": datetime(2024, 2, 29, 23, 0, 0, tzinfo=timezone.utc),
        "end_date": datetime(2024, 3, 31, 22, 0, 0, tzinfo=timezone.utc),
    }


def test_cache_key_and_endpoint_validate_year_and_month_periods():
    assert build_revenue_cache_key("tenant-a", "prop-001", 2024, 3) == "revenue:tenant-a:prop-001:2024-03"
    assert build_revenue_cache_key("tenant-a", "prop-001", 2024, 2) == "revenue:tenant-a:prop-001:2024-02"
    assert build_revenue_cache_key("tenant-a", "prop-001") == "revenue:tenant-a:prop-001"

    try:
        build_revenue_cache_key("tenant-a", "prop-001", year=2024, month=None)
        raise AssertionError("Expected ValueError for partial year/month")
    except ValueError:
        pass

    try:
        asyncio.run(
            get_dashboard_summary(
                property_id="prop-001",
                year=2024,
                month=None,
                current_user=SimpleNamespace(tenant_id="tenant-a"),
            )
        )
        raise AssertionError("Expected HTTP 422 for partial year/month")
    except HTTPException as exc:
        assert exc.status_code == 422
