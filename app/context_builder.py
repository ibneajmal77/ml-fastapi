import tiktoken

from app.config import Settings
from app.safety import SafetyPolicy
from app.schemas import ChatMessage


class ContextBuilder:
    def __init__(self, settings: Settings, safety_policy: SafetyPolicy) -> None:
        self.settings = settings
        self.safety_policy = safety_policy
        self.encoding = tiktoken.get_encoding("cl100k_base")

    def truncate_user_input(self, text: str) -> tuple[str, bool]:
        tokens = self.encoding.encode(text)
        if len(tokens) <= self.settings.truncate_input_tokens or not self.settings.enable_input_truncation:
            return text, False
        truncated = self.encoding.decode(tokens[: self.settings.truncate_input_tokens])
        suffix = "\n[TRUNCATED_TO_TOKEN_BUDGET]"
        return truncated + suffix, True

    def constrain_history(self, messages: list[ChatMessage]) -> list[ChatMessage]:
        total = 0
        kept: list[ChatMessage] = []
        for message in reversed(messages):
            tokens = len(self.encoding.encode(message.content))
            if total + tokens > self.settings.max_retrieval_context_tokens:
                break
            total += tokens
            kept.append(message)
        return list(reversed(kept))

    def isolate_tool_result(self, tool_name: str, result: dict) -> str:
        return self.safety_policy.sanitize_external_content(
            text=str(result),
            source=f"tool_{tool_name}",
        )
