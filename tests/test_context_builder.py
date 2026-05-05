from app.config import Settings
from app.context_builder import ContextBuilder
from app.safety import SafetyPolicy


def test_context_builder_truncates_long_input():
    settings = Settings(truncate_input_tokens=5, enable_input_truncation=True)
    builder = ContextBuilder(settings, SafetyPolicy(enabled=True))
    text, truncated = builder.truncate_user_input("one two three four five six seven")
    assert truncated is True
    assert "[TRUNCATED_TO_TOKEN_BUDGET]" in text
