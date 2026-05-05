from typing import Any

from app.config import Settings

try:
    from azure.identity.aio import DefaultAzureCredential
    from azure.keyvault.secrets.aio import SecretClient
except ImportError:  # pragma: no cover
    DefaultAzureCredential = None
    SecretClient = None


class SecretProvider:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.credential = None
        self.client = None

    async def initialize(self) -> None:
        if not self.settings.enable_key_vault or not self.settings.azure_key_vault_url:
            return
        if DefaultAzureCredential is None or SecretClient is None:
            raise RuntimeError("Azure Key Vault dependencies are not installed")
        self.credential = DefaultAzureCredential()
        self.client = SecretClient(vault_url=self.settings.azure_key_vault_url, credential=self.credential)

    async def close(self) -> None:
        if self.client is not None:
            await self.client.close()
        if self.credential is not None:
            await self.credential.close()

    async def apply_runtime_secrets(self, settings: Settings) -> Settings:
        if self.client is None:
            return settings
        overrides: dict[str, Any] = {}
        secret_map = {
            "azure_openai_api_key": "azure-openai-api-key",
            "azure_openai_endpoint": "azure-openai-endpoint",
            "langfuse_public_key": "langfuse-public-key",
            "langfuse_secret_key": "langfuse-secret-key",
            "redis_url": "redis-url",
            "enterprise_api_base_url": "enterprise-api-base-url",
            "enterprise_api_audience": "enterprise-api-audience",
        }
        for field_name, secret_name in secret_map.items():
            full_name = self._secret_name(secret_name)
            try:
                secret = await self.client.get_secret(full_name)
            except Exception:
                continue
            if secret.value:
                overrides[field_name] = secret.value
        return settings.model_copy(update=overrides)

    def _secret_name(self, name: str) -> str:
        prefix = self.settings.key_vault_secret_prefix.strip()
        return f"{prefix}{name}" if prefix else name
