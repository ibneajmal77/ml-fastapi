import hashlib
from pathlib import Path
from statistics import mean
from typing import Any

import yaml
from redis.asyncio import Redis

from app.schemas import ExperimentAssignment, ExperimentOutcome


class ExperimentRegistry:
    def __init__(self, registry_path: str, redis_client: Redis) -> None:
        self.registry_path = Path(registry_path)
        self.redis = redis_client
        self._registry = self._load()

    def _load(self) -> dict[str, Any]:
        with self.registry_path.open("r", encoding="utf-8") as handle:
            return yaml.safe_load(handle) or {}

    def get_route_experiment(self, route: str) -> dict[str, Any]:
        experiments = self._registry.get("experiments", {})
        return experiments.get(route, {"name": "default", "variants": [{"name": "control", "weight": 1.0}]})

    def assign(self, route: str, user_id: str, session_id: str) -> str:
        config = self.get_route_experiment(route)
        variants = config.get("variants", [{"name": "control", "weight": 1.0}])
        digest = hashlib.sha256(f"{route}:{user_id}:{session_id}".encode("utf-8")).hexdigest()
        bucket = int(digest[:8], 16) % 10000
        cumulative = 0
        for variant in variants:
            cumulative += int(float(variant.get("weight", 1.0)) * 10000)
            if bucket < cumulative:
                return str(variant["name"])
        return str(variants[0]["name"])

    async def log_assignment(self, assignment: ExperimentAssignment) -> None:
        await self.redis.rpush("experiments:assignments", assignment.model_dump_json())

    async def recent_assignments(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = await self.redis.lrange("experiments:assignments", -limit, -1)
        return [ExperimentAssignment.model_validate_json(row).model_dump() for row in rows]

    async def log_outcome(self, outcome: ExperimentOutcome) -> None:
        await self.redis.rpush("experiments:outcomes", outcome.model_dump_json())

    async def evaluate_experiment(self, route: str) -> dict[str, Any]:
        config = self.get_route_experiment(route)
        experiment_name = str(config.get("name", "default"))
        min_success_rate = float(config.get("min_success_rate", 0.95))
        max_latency_ms = float(config.get("max_latency_ms", 4000.0))
        rows = await self.redis.lrange("experiments:outcomes", 0, -1)
        outcomes: list[ExperimentOutcome] = []
        for row in rows:
            outcome = ExperimentOutcome.model_validate_json(row)
            if outcome.route == route and outcome.experiment == experiment_name:
                outcomes.append(outcome)
        grouped: dict[str, list[ExperimentOutcome]] = {}
        for outcome in outcomes:
            grouped.setdefault(outcome.variant, []).append(outcome)
        variants: dict[str, Any] = {}
        for variant, items in grouped.items():
            variants[variant] = {
                "count": len(items),
                "success_rate": sum(1 for item in items if item.success) / len(items),
                "avg_score": mean(item.score for item in items),
                "avg_latency_ms": mean(item.latency_ms for item in items),
            }
        winner, winner_stats = max(
            variants.items(),
            key=lambda pair: (pair[1]["success_rate"], pair[1]["avg_score"], -pair[1]["avg_latency_ms"]),
            default=("control", {}),
        )
        action = "insufficient_data"
        if winner_stats:
            if winner_stats["success_rate"] < min_success_rate or winner_stats["avg_latency_ms"] > max_latency_ms:
                action = "stop_experiment"
            elif winner != "control":
                action = "promote_winner"
            else:
                action = "keep_control"
        return {
            "experiment": experiment_name,
            "route": route,
            "variants": variants,
            "winner": winner,
            "guardrails": {
                "min_success_rate": min_success_rate,
                "max_latency_ms": max_latency_ms,
            },
            "recommended_action": action,
        }

    async def recent_outcomes(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = await self.redis.lrange("experiments:outcomes", -limit, -1)
        return [ExperimentOutcome.model_validate_json(row).model_dump() for row in rows]

    def list_experiments(self) -> dict[str, Any]:
        return self._registry
