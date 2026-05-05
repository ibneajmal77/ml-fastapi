import json
from pathlib import Path
from statistics import mean
from typing import Any

from redis.asyncio import Redis


class OfflineAnalytics:
    def __init__(self, redis_client: Redis) -> None:
        self.redis = redis_client

    async def build_quality_report(self) -> dict[str, Any]:
        router_rows = await self.redis.lrange("router:decisions", 0, -1)
        cache_rows = await self.redis.lrange("cache:events", 0, -1)
        experiment_rows = await self.redis.lrange("experiments:assignments", 0, -1)
        router_events = [json.loads(row) for row in router_rows]
        cache_events = [json.loads(row) for row in cache_rows]
        experiment_events = [json.loads(row) for row in experiment_rows]
        learned_confidences = [
            event["confidence"] for event in router_events if event.get("router_source") == "learned"
        ]
        cache_hit_rate = (
            sum(1 for event in cache_events if event.get("result") == "hit") / len(cache_events)
            if cache_events
            else 0.0
        )
        return {
            "router_events": len(router_events),
            "avg_learned_router_confidence": mean(learned_confidences) if learned_confidences else 0.0,
            "cache_events": len(cache_events),
            "cache_hit_rate": cache_hit_rate,
            "experiment_assignments": len(experiment_events),
        }

    async def write_quality_report(self, output_path: str) -> str:
        report = await self.build_quality_report()
        target = Path(output_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(report, indent=2), encoding="utf-8")
        return str(target)
