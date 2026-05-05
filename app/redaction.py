import re

from app.schemas import SanitizedContent


class PiiRedactor:
    def __init__(self) -> None:
        self.patterns = [
            ("email", re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)),
            ("phone", re.compile(r"\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b")),
            ("ssn", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
            ("token", re.compile(r"(?i)\b(?:api[_ -]?key|secret|token|password)\b\s*[:=]\s*['\"]?[^,'\"} ]+")),
        ]

    def sanitize(self, text: str) -> SanitizedContent:
        redactions: list[str] = []
        sanitized = text
        for label, pattern in self.patterns:
            if pattern.search(sanitized):
                redactions.append(label)
                sanitized = pattern.sub(f"[REDACTED_{label.upper()}]", sanitized)
        return SanitizedContent(text=sanitized, redactions=redactions)
