import asyncio
from decimal import Decimal
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from app.api.v1.dashboard import get_dashboard_summary
from app.services.reservations import format_currency_amount


def test_sub_cent_reservations_sum_without_cent_drift():
    # Matches seed.sql res-dec-1, res-dec-2, res-dec-3
    amounts = [Decimal("333.333"), Decimal("333.333"), Decimal("333.334")]

    # Summing at full precision yields exact $1,000.00 (rounding early would lose 1 cent -> $999.99)
    exact_sum = sum(amounts, Decimal("0"))
    assert exact_sum == Decimal("1000.000")
    assert format_currency_amount(exact_sum) == "1000.00"


def test_format_currency_amount_avoids_ieee754_float_rounding_traps():
    # Classic binary float traps: float round(1.005, 2) == 1.0 and round(2.675, 2) == 2.67
    assert format_currency_amount("1.005") == "1.01"
    assert format_currency_amount("2.675") == "2.68"
    assert format_currency_amount(Decimal("0.1") + Decimal("0.2")) == "0.30"
    assert format_currency_amount("0.00") == "0.00"
    assert format_currency_amount("1234567890.125") == "1234567890.13"


def test_dashboard_summary_serializes_exact_decimal_strings_not_floats():
    verify_mock = AsyncMock(return_value=True)
    summary_mock = AsyncMock(
        return_value={
            "property_id": "prop-001",
            "tenant_id": "tenant-a",
            "total": "1000.005",
            "currency": "USD",
            "count": 3,
            "year": 2024,
            "month": 3,
            "timezone": "Europe/Paris",
        }
    )

    with (
        patch("app.api.v1.dashboard.verify_property_ownership", verify_mock),
        patch("app.api.v1.dashboard.get_revenue_summary", summary_mock),
    ):
        response = asyncio.run(
            get_dashboard_summary(
                property_id="prop-001",
                year=2024,
                month=3,
                current_user=SimpleNamespace(tenant_id="tenant-a"),
            )
        )

    assert isinstance(response["total_revenue"], str)
    assert response["total_revenue"] == "1000.01"
    assert response["total_revenue_exact"] == "1000.005"

    # Ensure JSON serialization preserves exact decimal strings
    parsed = json.loads(json.dumps(response))
    assert parsed["total_revenue"] == "1000.01"
    assert parsed["total_revenue_exact"] == "1000.005"
