import asyncio

from app.schemas import WorkflowRequest, WorkflowStep
from app.workflows import WorkflowEngine


class FakeGateway:
    async def execute(self, name, arguments, request):
        return {"name": name, "arguments": arguments, "tenant_id": request.tenant_id}


def test_workflow_engine_runs_all_steps():
    engine = WorkflowEngine(FakeGateway())

    async def run():
        result = await engine.run(
            WorkflowRequest(
                user_id="u1",
                tenant_id="t1",
                session_id="s1",
                steps=[
                    WorkflowStep(tool_name="enterprise_search", arguments={"query": "policy"}),
                    WorkflowStep(tool_name="email_draft", arguments={"subject": "Update"}),
                ],
            )
        )
        assert result.completed is True
        assert len(result.steps) == 2

    asyncio.run(run())
