from collections.abc import AsyncIterator

from app.schemas import ChatResponse, UsageStats


class FakeAuth:
    async def require_user(self, authorization=None):
        return {
            "sub": "test-user",
            "oid": "principal-123",
            "tid": "test-tenant",
            "connectors": ["search", "email", "crm"],
            "roles": ["admin"],
        }

    def principal_id(self, claims):
        return claims["oid"]

    def tenant_id(self, claims, fallback="default-tenant"):
        return claims.get("tid", fallback)

    def allowed_connectors(self, claims):
        return claims.get("connectors", [])

    def ensure_admin(self, claims):
        return claims


class FakeService:
    def __init__(self):
        self.authenticator = FakeAuth()
        self.calls = []

    async def chat(self, request):
        self.calls.append(("chat", request))
        return ChatResponse(
            route="simple_chat",
            model="gpt-4o-mini",
            answer="test answer",
            usage=UsageStats(prompt_tokens=1, completion_tokens=1, total_tokens=2),
            safety={"allowed": True},
            retrieval_results=[],
        )

    async def stream_chat(self, request) -> AsyncIterator[str]:
        self.calls.append(("stream", request))
        yield 'data: {"type":"token","content":"hello"}\n\n'
        yield 'data: {"type":"done","data":{"answer":"hello world"}}\n\n'

    class _Costs:
        async def snapshot(self):
            return {"users": {}, "routes": {}, "models": {}}

    class _Experiments:
        def list_experiments(self):
            return {"experiments": {}}

        async def recent_assignments(self):
            return []

        async def recent_outcomes(self):
            return []

        async def evaluate_experiment(self, route):
            return {"route": route}

        async def log_outcome(self, outcome):
            return None

    class _Analytics:
        async def build_quality_report(self):
            return {"ok": True}

    costs = _Costs()
    experiments = _Experiments()
    analytics = _Analytics()

    class _Admin:
        async def retrain_router(self):
            return {"status": "ok"}

        async def rollback_router(self):
            return {"status": "ok"}

        async def update_experiment(self, request):
            return {"route": request.route}

        async def invalidate_cache(self, request):
            return None

    class _Ingestion:
        async def ingest(self, tenant_id, request):
            return 1

    class _Workflows:
        async def run(self, request):
            return {"completed": True, "steps": []}

    admin = _Admin()
    ingestion = _Ingestion()
    workflows = _Workflows()
