from dataclasses import dataclass

from redis.asyncio import Redis

from app.config import Settings
from app.schemas import UsageStats


@dataclass(slots=True)
class CostBreakdown:
    estimated_cost_usd: float
    prompt_cost_usd: float
    completion_cost_usd: float


class CostTracker:
    def __init__(self, settings: Settings, redis_client: Redis) -> None:
        self.settings = settings
        self.redis = redis_client

    def estimate(self, model: str, usage: UsageStats) -> CostBreakdown:
        is_small = model == self.settings.azure_openai_small_chat_deployment
        input_rate = (
            self.settings.cost_input_per_1k_small if is_small else self.settings.cost_input_per_1k_large
        )
        output_rate = (
            self.settings.cost_output_per_1k_small if is_small else self.settings.cost_output_per_1k_large
        )
        prompt_cost = (usage.prompt_tokens / 1000.0) * input_rate
        completion_cost = (usage.completion_tokens / 1000.0) * output_rate
        return CostBreakdown(
            estimated_cost_usd=prompt_cost + completion_cost,
            prompt_cost_usd=prompt_cost,
            completion_cost_usd=completion_cost,
        )

    async def record(self, user_id: str, route: str, model: str, cost: CostBreakdown) -> None:
        async with self.redis.pipeline(transaction=True) as pipe:
            await pipe.hincrbyfloat("cost:totals:user", user_id, cost.estimated_cost_usd)
            await pipe.hincrbyfloat("cost:totals:route", route, cost.estimated_cost_usd)
            await pipe.hincrbyfloat("cost:totals:model", model, cost.estimated_cost_usd)
            await pipe.execute()

    async def snapshot(self) -> dict[str, dict[str, float]]:
        users = {k: float(v) for k, v in (await self.redis.hgetall("cost:totals:user")).items()}
        routes = {k: float(v) for k, v in (await self.redis.hgetall("cost:totals:route")).items()}
        models = {k: float(v) for k, v in (await self.redis.hgetall("cost:totals:model")).items()}
        return {"users": users, "routes": routes, "models": models}
