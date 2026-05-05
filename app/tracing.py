from contextlib import suppress
from typing import Any

from app.config import Settings
from app.redaction import PiiRedactor

try:
    from langfuse import Langfuse
except ImportError:  # pragma: no cover
    Langfuse = None


class TraceClient:
    def __init__(self, settings: Settings) -> None:
        self.redactor = PiiRedactor()
        self.enabled = bool(
            settings.langfuse_public_key and settings.langfuse_secret_key and Langfuse is not None
        )
        self.client = None
        if self.enabled:
            self.client = Langfuse(
                public_key=settings.langfuse_public_key,
                secret_key=settings.langfuse_secret_key,
                host=settings.langfuse_host,
            )

    def trace_request(self, name: str, user_id: str, metadata: dict[str, Any]) -> Any:
        if not self.client:
            return None
        return self.client.trace(name=name, user_id=user_id, metadata=metadata)

    def record_generation(
        self,
        trace: Any,
        model: str,
        input_payload: Any,
        output_payload: Any,
        usage: dict[str, Any],
    ) -> None:
        if not trace:
            return
        with suppress(Exception):
            sanitized_input = self._sanitize_payload(input_payload)
            sanitized_output = self._sanitize_payload(output_payload)
            trace.generation(
                name="chat_completion",
                model=model,
                input=sanitized_input,
                output=sanitized_output,
                usage_details=usage,
            )

    def _sanitize_payload(self, payload: Any) -> Any:
        if isinstance(payload, str):
            return self.redactor.sanitize(payload).text
        if isinstance(payload, dict):
            return {key: self._sanitize_payload(value) for key, value in payload.items()}
        if isinstance(payload, list):
            return [self._sanitize_payload(value) for value in payload]
        return payload
