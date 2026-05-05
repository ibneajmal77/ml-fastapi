from __future__ import annotations

import base64
import json
from dataclasses import dataclass

from fastapi import HTTPException, Request

from app.config import Settings


@dataclass
class AuthContext:
    user_id: str
    tenant_id: str
    roles: list[str]
    raw_claims: dict[str, object]

    @property
    def is_admin(self) -> bool:
        return "rag-admin" in self.roles


class AuthService:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def authenticate(self, request: Request) -> AuthContext:
        if not self._settings.enable_auth:
            return AuthContext(
                user_id=request.headers.get("x-dev-user-id", self._settings.dev_default_user_id),
                tenant_id=request.headers.get("x-dev-tenant-id", self._settings.dev_default_tenant_id),
                roles=self._split_csv_header(
                    request.headers.get("x-dev-roles"),
                    self._settings.dev_default_roles,
                ),
                raw_claims={"mode": "dev"},
            )

        authorization = request.headers.get("authorization", "")
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token:
            raise HTTPException(status_code=401, detail="Missing bearer token")

        claims = self._decode_unverified_claims(token)
        tenant_id = str(
            claims.get("tid")
            or claims.get("tenant_id")
            or claims.get("tenant")
            or self._settings.dev_default_tenant_id
        )
        if self._settings.auth_allowed_tenants and tenant_id not in self._settings.auth_allowed_tenants:
            raise HTTPException(status_code=403, detail="Tenant is not allowed")
        user_id = str(
            claims.get("oid")
            or claims.get("sub")
            or claims.get("preferred_username")
            or claims.get("upn")
            or "unknown-user"
        )
        roles = self._extract_roles(claims)
        return AuthContext(
            user_id=user_id,
            tenant_id=tenant_id,
            roles=roles,
            raw_claims=claims,
        )

    def require_admin(self, ctx: AuthContext) -> None:
        admin_roles = set(self._settings.auth_admin_roles)
        if not admin_roles.intersection(ctx.roles):
            raise HTTPException(status_code=403, detail="Admin role required")

    def _decode_unverified_claims(self, token: str) -> dict[str, object]:
        parts = token.split(".")
        if len(parts) < 2:
            raise HTTPException(status_code=401, detail="Malformed bearer token")
        payload = parts[1] + "=" * (-len(parts[1]) % 4)
        try:
            decoded = base64.urlsafe_b64decode(payload.encode("utf-8")).decode("utf-8")
            data = json.loads(decoded)
        except Exception as exc:
            raise HTTPException(status_code=401, detail=f"Token decode failed: {exc}") from exc
        if not isinstance(data, dict):
            raise HTTPException(status_code=401, detail="Token payload is invalid")
        return data

    @staticmethod
    def _extract_roles(claims: dict[str, object]) -> list[str]:
        values = claims.get("roles") or claims.get("role") or []
        if isinstance(values, str):
            return [values]
        if isinstance(values, list):
            return [str(value) for value in values]
        return []

    @staticmethod
    def _split_csv_header(raw: str | None, default: list[str]) -> list[str]:
        if not raw:
            return list(default)
        return [part.strip() for part in raw.split(",") if part.strip()]
