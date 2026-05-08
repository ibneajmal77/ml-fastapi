import asyncio

import yaml

from app.experiments import ExperimentRegistry
from app.retrieval import RetrievalIndex
from app.router_learning import RouterRegistry, RouterTrainer
from app.schemas import CacheInvalidateRequest, ExperimentUpdateRequest
from app.versioning import namespaced_key


class AdminService:
    def __init__(
        self,
        experiments: ExperimentRegistry,
        retrieval: RetrievalIndex,
        router_registry: RouterRegistry,
        router_trainer: RouterTrainer,
        redis_client,
    ) -> None:
        self.experiments = experiments
        self.retrieval = retrieval
        self.router_registry = router_registry
        self.router_trainer = router_trainer
        self.redis = redis_client

    async def invalidate_cache(self, request: CacheInvalidateRequest) -> None:
        pattern = namespaced_key("scache", request.tenant_id)
        async for key in self.redis.scan_iter(match=f"{pattern}*"):
            if request.user_id and f":{request.user_id}:" not in key:
                continue
            if request.route and f":{request.route}:" not in key:
                continue
            await self.redis.delete(key)

    async def retrain_router(self) -> dict:
        summary = await asyncio.to_thread(self.router_trainer.train)
        return {"records": summary.records, "output_path": summary.output_path, "eval_accuracy": summary.eval_accuracy}

    async def rollback_router(self) -> dict:
        record = await asyncio.to_thread(self.router_registry.rollback)
        return record.model_dump() if record else {"status": "no_previous_model"}

    async def update_experiment(self, request: ExperimentUpdateRequest) -> dict:
        return await asyncio.to_thread(self._update_experiment_sync, request)

    def _update_experiment_sync(self, request: ExperimentUpdateRequest) -> dict:
        registry = self.experiments.list_experiments()
        route_config = registry.setdefault("experiments", {}).setdefault(request.route, {"name": request.route, "variants": []})
        route_config["variants"] = [
            {"name": variant_name, "weight": weight}
            for variant_name, weight in request.variant_weights.items()
        ]
        self.experiments.registry_path.write_text(yaml.safe_dump(registry), encoding="utf-8")
        self.experiments._registry = registry
        return route_config
