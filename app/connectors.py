from typing import Any

import httpx
from redis.asyncio import Redis

from app.config import Settings
from app.schemas import ConnectorAuditEvent, ConnectorContext
from app.versioning import namespaced_key


class ConnectorManager:
    def __init__(self, settings: Settings, redis_client: Redis) -> None:
        self.settings = settings
        self.redis = redis_client

    async def invoke(
        self,
        connector: str,
        action: str,
        payload: dict[str, Any],
        context: ConnectorContext,
    ) -> dict[str, Any]:
        await self._enforce_quota(connector, context)
        allowed, reason = self._authorize(connector, context)
        await self._audit(connector, action, context, allowed, reason)
        if not allowed:
            raise PermissionError(reason)
        if not self.settings.enterprise_api_base_url:
            return {"mode": "stub", "connector": connector, "action": action, "payload": payload}
        return await self._call_remote(connector, action, payload, context)

    async def _call_remote(
        self,
        connector: str,
        action: str,
        payload: dict[str, Any],
        context: ConnectorContext,
    ) -> dict[str, Any]:
        url = f"{self.settings.enterprise_api_base_url.rstrip('/')}/{connector}/{action}"
        headers = {
            "x-user-id": context.principal_id or context.user_id,
            "x-tenant-id": context.tenant_id,
            "x-request-id": context.request_id,
        }
        async with httpx.AsyncClient(timeout=self.settings.connector_timeout_seconds) as client:
            response = await client.post(url, json=payload, headers=headers)
            response.raise_for_status()
            return response.json()

    async def _enforce_quota(self, connector: str, context: ConnectorContext) -> None:
        key = namespaced_key("connectorquota", context.tenant_id, context.user_id, connector)
        async with self.redis.pipeline(transaction=True) as pipe:
            await pipe.incr(key)
            await pipe.expire(key, 60)
            count, _ = await pipe.execute()
        if int(count) > max(10, self.settings.requests_per_minute // 2):
            raise PermissionError(f"Connector quota exceeded for {connector}")

    def _authorize(self, connector: str, context: ConnectorContext) -> tuple[bool, str]:
        if self.settings.enable_auth and not context.allowed_connectors:
            return False, "No connector permissions granted"
        if context.allowed_connectors and connector not in context.allowed_connectors:
            return False, f"Connector {connector} not allowed for user"
        return True, "allowed"

    async def _audit(
        self,
        connector: str,
        action: str,
        context: ConnectorContext,
        allowed: bool,
        reason: str,
    ) -> None:
        event = ConnectorAuditEvent(
            connector=connector,
            action=action,
            user_id=context.user_id,
            tenant_id=context.tenant_id,
            allowed=allowed,
            reason=reason,
        )
        await self.redis.rpush(namespaced_key("connectors", "audit"), event.model_dump_json())
