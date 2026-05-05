from pathlib import Path

from app.config import Settings
from app.prompts import PromptRegistry


def test_prompt_registry_selects_stable_variant():
    settings = Settings(prompt_registry_path=str(Path("prompts/registry.yaml")))
    registry = PromptRegistry(settings)
    first = registry.select("default", user_id="u1", session_id="s1")
    second = registry.select("default", user_id="u1", session_id="s1")
    assert first.version == "v1"
    assert first.variant == second.variant
