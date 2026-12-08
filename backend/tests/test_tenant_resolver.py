import asyncio
from datetime import datetime, timedelta, timezone

from jose import jwt

from app.config import settings
from app.core.tenant_resolver import TenantResolver


def test_resolve_tenant_id_reads_verified_jwt_claims():
    token = jwt.encode(
        {
            "id": "user-custom",
            "email": "custom@othercompany.com",
            "app_metadata": {"tenant_id": "tenant-c"},
            "aud": "authenticated",
            "exp": datetime.now(timezone.utc) + timedelta(hours=1),
        },
        settings.secret_key,
        algorithm="HS256",
    )

    tenant_id = asyncio.run(
        TenantResolver.resolve_tenant_id(
            user_id="user-custom",
            user_email="custom@othercompany.com",
            token=token,
        )
    )
    assert tenant_id == "tenant-c"


def test_resolve_tenant_id_fails_closed_for_unknown_user_without_valid_claim():
    tenant_id = asyncio.run(
        TenantResolver.resolve_tenant_id(
            user_id="user-unknown",
            user_email="stranger@example.com",
            token=None,
        )
    )
    assert tenant_id is None


def test_resolve_tenant_id_ignores_forged_jwt_signature():
    forged_token = jwt.encode(
        {
            "id": "user-attacker",
            "email": "attacker@example.com",
            "app_metadata": {"tenant_id": "tenant-a"},
            "aud": "authenticated",
            "exp": datetime.now(timezone.utc) + timedelta(hours=1),
        },
        "wrong_signing_secret",
        algorithm="HS256",
    )

    tenant_id = asyncio.run(
        TenantResolver.resolve_tenant_id(
            user_id="user-attacker",
            user_email="attacker@example.com",
            token=forged_token,
        )
    )
    assert tenant_id is None


def test_resolve_tenant_id_maps_known_client_accounts():
    assert (
        asyncio.run(
            TenantResolver.resolve_tenant_id("user-sunset", "sunset@propertyflow.com")
        )
        == "tenant-a"
    )
    assert (
        asyncio.run(
            TenantResolver.resolve_tenant_id("user-ocean", "ocean@propertyflow.com")
        )
        == "tenant-b"
    )
