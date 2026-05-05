import hashlib
from pathlib import Path
from typing import Any

import yaml

from app.config import Settings
from app.experiments import ExperimentRegistry
from app.schemas import PromptSelection


class PromptRegistry:
    def __init__(self, settings: Settings, experiments: ExperimentRegistry | None = None) -> None:
        self.settings = settings
        self.registry_path = Path(settings.prompt_registry_path)
        self._registry = self._load_registry()
        self.experiments = experiments

    def _load_registry(self) -> dict[str, Any]:
        with self.registry_path.open("r", encoding="utf-8") as handle:
            return yaml.safe_load(handle)

    def select(self, route: str, user_id: str, session_id: str) -> PromptSelection:
        prompts = self._registry.get("prompts", {})
        route_config = prompts.get(route, prompts.get("default"))
        if route_config is None:
            raise ValueError(f"No prompt configuration found for route {route}")

        variants = route_config.get("variants", [{"name": "control", "weight": 1, "template": ""}])
        experiment_name = "default"
        forced_variant = None
        if self.experiments is not None:
            experiment = self.experiments.get_route_experiment(route)
            experiment_name = str(experiment.get("name", "default"))
            forced_variant = self.experiments.assign(route, user_id, session_id)
        chosen = self._choose_variant(route, user_id, session_id, variants, forced_variant)
        system_prompt = chosen["template"].strip()
        if not system_prompt:
            system_prompt = "You are an internal enterprise copilot."
        return PromptSelection(
            route=route,
            system_prompt=system_prompt,
            version=str(route_config.get("version", "v1")),
            variant=str(chosen.get("name", "control")),
            experiment=experiment_name,
            temperature=float(chosen.get("temperature", 0.0)),
        )

    def _choose_variant(
        self,
        route: str,
        user_id: str,
        session_id: str,
        variants: list[dict[str, Any]],
        forced_variant: str | None = None,
    ) -> dict[str, Any]:
        if forced_variant is not None:
            for variant in variants:
                if str(variant.get("name")) == forced_variant:
                    return variant
        bucket_input = f"{self.settings.prompt_experiment_salt}:{route}:{user_id}:{session_id}"
        digest = hashlib.sha256(bucket_input.encode("utf-8")).hexdigest()
        bucket = int(digest[:8], 16) % 10000
        cumulative = 0
        for variant in variants:
            weight = int(float(variant.get("weight", 1)) * 10000)
            cumulative += weight
            if bucket < cumulative:
                return variant
        return variants[0]
