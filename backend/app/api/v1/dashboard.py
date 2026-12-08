from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.auth import authenticate_request as get_current_user
from app.services.cache import get_revenue_summary
from app.services.reservations import list_tenant_properties, verify_property_ownership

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
    current_user: Any = Depends(get_current_user),
) -> Dict[str, Any]:
    tenant_id = _require_tenant_id(current_user)

    if not await verify_property_ownership(property_id, tenant_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Property not found",
        )

    revenue_data = await get_revenue_summary(property_id, tenant_id)

    total_revenue_float = float(revenue_data["total"])

    return {
        "property_id": revenue_data["property_id"],
        "total_revenue": total_revenue_float,
        "currency": revenue_data["currency"],
        "reservations_count": revenue_data["count"],
    }
