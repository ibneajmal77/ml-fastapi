import json
import re
from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class ToolPolicy:
    max_argument_chars: int = 512
    read_only_only: bool = True
    blocked_patterns: tuple[str, ...] = ("ignore previous", "system prompt", "password", "secret")


@dataclass(slots=True)
class ToolSpec:
    name: str
    read_only: bool
    pii_fields: tuple[str, ...] = ()


class ToolSandbox:
    def __init__(self, policy: ToolPolicy | None = None) -> None:
        self.policy = policy or ToolPolicy()

    def validate_call(self, spec: ToolSpec, arguments: dict[str, Any]) -> None:
        raw = json.dumps(arguments)
        if len(raw) > self.policy.max_argument_chars:
            raise ValueError(f"Tool call rejected for {spec.name}: arguments too large")
        if self.policy.read_only_only and not spec.read_only:
            raise ValueError(f"Tool call rejected for {spec.name}: write actions disabled")
        lowered = raw.lower()
        for pattern in self.policy.blocked_patterns:
            if pattern in lowered:
                raise ValueError(f"Tool call rejected for {spec.name}: blocked content detected")

    def sanitize_output(self, spec: ToolSpec, result: dict[str, Any]) -> dict[str, Any]:
        payload = json.dumps(result)
        payload = re.sub(r"(?i)(api[_ -]?key|password|secret|token)\s*[:=]\s*['\"]?[^,'\"} ]+", r"\1=[REDACTED]", payload)
        for field in spec.pii_fields:
            payload = re.sub(fr'"{re.escape(field)}"\s*:\s*"[^"]+"', f'"{field}":"[REDACTED]"', payload)
        return json.loads(payload)
