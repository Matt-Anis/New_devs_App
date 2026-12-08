from decimal import Decimal
from typing import Annotated, Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.auth import authenticate_request as get_current_user
from app.services.cache import get_revenue_summary
from app.services.reservations import (
    format_currency_amount,
    list_tenant_properties,
    verify_property_ownership,
)

router = APIRouter()


def _require_tenant_id(current_user: Any) -> str:
    tenant_id = getattr(current_user, "tenant_id", None)
    if not tenant_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tenant context required",
        )
    return tenant_id


@router.get("/dashboard/properties")
async def get_dashboard_properties(
    current_user: Any = Depends(get_current_user),
) -> Dict[str, List[Dict[str, str]]]:
    tenant_id = _require_tenant_id(current_user)
    properties = await list_tenant_properties(tenant_id)
    return {"properties": properties}


@router.get("/dashboard/summary")
async def get_dashboard_summary(
    property_id: str,
    year: Annotated[Optional[int], Query(ge=2000, le=2100)] = None,
    month: Annotated[Optional[int], Query(ge=1, le=12)] = None,
    current_user: Any = Depends(get_current_user),
) -> Dict[str, Any]:
    tenant_id = _require_tenant_id(current_user)

    if (year is None) != (month is None):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Both year and month must be provided together",
        )

    if not await verify_property_ownership(property_id, tenant_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Property not found",
        )

    revenue_data = await get_revenue_summary(
        property_id,
        tenant_id,
        year=year,
        month=month,
    )

    raw_total = Decimal(str(revenue_data["total"]))
    formatted_total = format_currency_amount(raw_total)

    response: Dict[str, Any] = {
        "property_id": revenue_data["property_id"],
        "total_revenue": formatted_total,
        "total_revenue_exact": str(raw_total),
        "currency": revenue_data["currency"],
        "reservations_count": revenue_data["count"],
    }
    if year is not None and month is not None:
        response["year"] = year
        response["month"] = month
        if "timezone" in revenue_data:
            response["timezone"] = revenue_data["timezone"]
    return response
