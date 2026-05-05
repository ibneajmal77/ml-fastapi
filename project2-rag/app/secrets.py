from __future__ import annotations

import os

from app.config import Settings


class SecretResolver:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def resolve(self) -> dict[str, str]:
        if not self._settings.enable_key_vault:
            return {}
        resolved: dict[str, str] = {}
        for name in self._settings.azure_key_vault_secret_names:
            env_name = name.upper().replace("-", "_")
            value = os.getenv(env_name, "")
            if value:
                resolved[env_name] = value
        return resolved
