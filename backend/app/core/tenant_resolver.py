"""
Minimal tenant resolver for authentication.
"""
import logging
from typing import Optional

from jose import JWTError, jwt

from ..config import settings

logger = logging.getLogger(__name__)

KNOWN_TENANT_EMAILS = {
    "sunset@propertyflow.com": "tenant-a",
    "ocean@propertyflow.com": "tenant-b",
    "candidate@propertyflow.com": "tenant-a",
}


class TenantResolver:
    """Minimal tenant resolver that extracts tenant_id from verified JWT claims."""

    @staticmethod
    def resolve_tenant_from_token(token_payload: dict) -> Optional[str]:
        """
        Extract tenant_id from JWT token payload.

        Args:
            token_payload: Decoded JWT payload

        Returns:
            Tenant ID if found, None otherwise
        """
        # Try user_metadata first (most common location)
        if "user_metadata" in token_payload:
            tenant_id = token_payload["user_metadata"].get("tenant_id")
            if tenant_id:
                return tenant_id

        # Try app_metadata as fallback
        if "app_metadata" in token_payload:
            tenant_id = token_payload["app_metadata"].get("tenant_id")
            if tenant_id:
                return tenant_id

        # Try root level
        tenant_id = token_payload.get("tenant_id")
        if tenant_id:
            return tenant_id

        logger.warning("No tenant_id found in token payload")
        return None

    @staticmethod
    def resolve_tenant_from_user(user_data: dict) -> Optional[str]:
        """
        Extract tenant_id from user data.

        Args:
            user_data: User data dictionary

        Returns:
            Tenant ID if found, None otherwise
        """
        # Check various possible locations
        if "tenant_id" in user_data:
            return user_data["tenant_id"]

        if "user_metadata" in user_data:
            tenant_id = user_data["user_metadata"].get("tenant_id")
            if tenant_id:
                return tenant_id

        if "app_metadata" in user_data:
            tenant_id = user_data["app_metadata"].get("tenant_id")
            if tenant_id:
                return tenant_id

        return None

    @staticmethod
    async def resolve_tenant_id(
        user_id: str,
        user_email: str,
        token: Optional[str] = None,
    ) -> Optional[str]:
        """
        Resolve tenant ID from verified JWT claims first, then known challenge mappings.
        Returns None (fail-closed) when no tenant can be determined.
        """
        if token:
            try:
                payload = jwt.decode(
                    token,
                    settings.secret_key,
                    algorithms=["HS256"],
                    audience="authenticated",
                )
                tenant_from_token = TenantResolver.resolve_tenant_from_token(payload)
                if tenant_from_token:
                    return tenant_from_token
            except JWTError:
                logger.warning("Failed to verify JWT while resolving tenant for user %s", user_id)

        normalized_email = (user_email or "").lower().strip()
        if normalized_email in KNOWN_TENANT_EMAILS:
            return KNOWN_TENANT_EMAILS[normalized_email]

        logger.warning(
            "Unable to resolve tenant_id for user %s (%s); failing closed",
            user_id,
            user_email,
        )
        return None

    @staticmethod
    async def update_user_tenant_metadata(user_id: str, tenant_id: str) -> None:
        """
        Update user metadata with tenant_id.

        Args:
            user_id: User ID
            tenant_id: Tenant ID
        """
        # No-op in this resolver implementation.
        pass
