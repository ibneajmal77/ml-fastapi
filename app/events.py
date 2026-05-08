import json

from redis.asyncio import Redis

from app.experiments import ExperimentRegistry
from app.metrics import ACTIVE_PROMPT_VERSION, PROMPT_VARIANT_ASSIGNMENT, ROUTER_DECISIONS
from app.schemas import ChatRequest, ExperimentAssignment, ExperimentOutcome


class EventRecorder:
    def __init__(self, redis_client: Redis, experiments: ExperimentRegistry) -> None:
        self.redis = redis_client
        self.experiments = experiments

    async def record_prompt_assignment(
        self,
        request: ChatRequest,
        route: str,
        version: str,
        variant: str,
        experiment: str,
    ) -> None:
        PROMPT_VARIANT_ASSIGNMENT.labels(
            route=route,
            version=version,
            variant=variant,
            experiment=experiment,
        ).inc()
        ACTIVE_PROMPT_VERSION.labels(
            route=route,
            version=version,
            variant=variant,
            experiment=experiment,
        ).set(1)
        await self.experiments.log_assignment(
            ExperimentAssignment(
                experiment=experiment,
                route=route,
                variant=variant,
                user_id=request.user_id,
                session_id=request.session_id,
            )
        )

    async def record_router_event(
        self,
        request: ChatRequest,
        route: str,
        source: str,
        confidence: float,
    ) -> None:
        ROUTER_DECISIONS.labels(route=route, source=source).inc()
        await self.redis.rpush(
            "router:decisions",
            json.dumps(
                {
                    "tenant_id": request.tenant_id,
                    "user_id": request.user_id,
                    "route": route,
                    "router_source": source,
                    "confidence": confidence,
                }
            ),
        )

    async def record_experiment_outcome(
        self,
        request: ChatRequest,
        route: str,
        variant: str,
        experiment: str,
        latency_ms: float,
        success: bool,
        score: float,
    ) -> None:
        await self.experiments.log_outcome(
            ExperimentOutcome(
                experiment=experiment,
                route=route,
                variant=variant,
                user_id=request.user_id,
                session_id=request.session_id,
                score=score,
                latency_ms=latency_ms,
                success=success,
            )
        )
