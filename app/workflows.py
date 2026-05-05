from app.schemas import ChatRequest, WorkflowRequest, WorkflowResult
from app.tools import ToolGateway


class WorkflowEngine:
    def __init__(self, tool_gateway: ToolGateway) -> None:
        self.tool_gateway = tool_gateway

    async def run(self, request: WorkflowRequest) -> WorkflowResult:
        steps: list[dict] = []
        chat_request = ChatRequest(
            user_id=request.user_id,
            tenant_id=request.tenant_id,
            session_id=request.session_id,
            message="workflow",
            allowed_connectors=request.allowed_connectors,
        )
        for step in request.steps:
            result = await self.tool_gateway.execute(step.tool_name, step.arguments, chat_request)
            steps.append({"tool_name": step.tool_name, "result": result})
        return WorkflowResult(completed=True, steps=steps)
