import time
from typing import Any

import httpx
from fastapi import Header, HTTPException, status
from jose import JWTError, jwt

from app.config import Settings


class JwksCache:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._keys: dict[str, dict[str, Any]] = {}
        self._expires_at: float = 0.0

    async def get_key(self, kid: str) -> dict[str, Any]:
        if time.time() >= self._expires_at or kid not in self._keys:
            await self._refresh()
        key = self._keys.get(kid)
        if key is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Unknown signing key")
        return key

    async def _refresh(self) -> None:
        tenant = self.settings.azure_ad_tenant_id
        if not tenant:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Azure AD tenant not configured")
        openid_url = f"https://login.microsoftonline.com/{tenant}/v2.0/.well-known/openid-configuration"
        async with httpx.AsyncClient(timeout=10.0) as client:
            config_response = await client.get(openid_url)
            config_response.raise_for_status()
            jwks_uri = config_response.json()["jwks_uri"]
            jwks_response = await client.get(jwks_uri)
            jwks_response.raise_for_status()
        keys = jwks_response.json().get("keys", [])
        self._keys = {key["kid"]: key for key in keys if "kid" in key}
        self._expires_at = time.time() + self.settings.azure_ad_jwks_ttl_seconds


class Authenticator:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.jwks_cache = JwksCache(settings)

    async def require_user(self, authorization: str | None = Header(default=None)) -> dict[str, Any]:
        if not self.settings.enable_auth:
            return {
                "sub": "local-dev-user",
                "oid": "local-dev-user",
                "roles": ["admin"],
                "connectors": ["calendar", "search", "crm", "directory", "tickets", "email"],
            }
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing bearer token")

        token = authorization.removeprefix("Bearer ").strip()
        try:
            header = jwt.get_unverified_header(token)
            key = await self.jwks_cache.get_key(header["kid"])
            claims = jwt.decode(
                token,
                key,
                algorithms=["RS256"],
                audience=self.settings.azure_ad_audience or None,
                issuer=self.settings.azure_ad_issuer or None,
                options={"verify_aud": bool(self.settings.azure_ad_audience)},
            )
        except JWTError as exc:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token") from exc
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="JWKS fetch failed") from exc

        tenant = claims.get("tid")
        if self.settings.azure_ad_tenant_id and tenant != self.settings.azure_ad_tenant_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid tenant")
        audience = claims.get("aud")
        if self.settings.azure_ad_audience and audience != self.settings.azure_ad_audience:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid token audience")
        return claims

    def principal_id(self, claims: dict[str, Any]) -> str:
        for key in ("oid", "sub", "preferred_username", "upn"):
            value = claims.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token missing principal identifier")

    def tenant_id(self, claims: dict[str, Any], fallback: str = "default-tenant") -> str:
        tenant = claims.get("tid")
        if isinstance(tenant, str) and tenant.strip():
            return tenant.strip()
        return fallback

    def allowed_connectors(self, claims: dict[str, Any]) -> list[str]:
        connectors = claims.get("connectors", [])
        if not isinstance(connectors, list):
            return []
        return [connector for connector in connectors if isinstance(connector, str) and connector.strip()]

    def ensure_admin(self, claims: dict[str, Any]) -> dict[str, Any]:
        if not self.settings.enable_auth:
            return claims

        principal_id = self.principal_id(claims)
        if principal_id in self.settings.admin_user_ids:
            return claims

        claim_roles = claims.get("roles", [])
        if isinstance(claim_roles, list) and any(role in self.settings.admin_roles for role in claim_roles):
            return claims

        claim_groups = claims.get("groups", [])
        if isinstance(claim_groups, list) and any(group in self.settings.admin_groups for group in claim_groups):
            return claims

        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin privileges required")
