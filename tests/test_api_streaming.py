import pytest
from fastapi.testclient import TestClient

from app.guards import RequestBudget
from app.main import app, get_service
from app.router import RouteDecision
from app.schemas import ChatRequest, PromptSelection, SafetyDecision, SanitizedContent
from app.service import CopilotService, PreparedChatContext
from tests.support import FakeService


def test_streaming_endpoint_emits_sse_chunks():
    service = FakeService()
    app.dependency_overrides[get_service] = lambda: service
    try:
        with TestClient(app) as client:
            with client.stream(
                "POST",
                "/v1/chat/stream",
                json={
                    "user_id": "u1",
                    "session_id": "s1",
                    "message": "stream this",
                },
            ) as response:
                body = "".join(
                    chunk.decode() if isinstance(chunk, bytes) else chunk
                    for chunk in response.iter_text()
                )
        assert response.status_code == 200
        assert 'data: {"type":"token","content":"hello"}' in body
        assert 'data: {"type":"done","data":{"answer":"hello world"}}' in body
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_stream_chat_logs_and_emits_sse_error_on_llm_failure(caplog):
    class FailingLlm:
        async def stream_text(self, **kwargs):
            raise RuntimeError("llm failed")
            yield ""

    service = CopilotService.__new__(CopilotService)
    service.settings = type("Settings", (), {"enable_tool_calls": False})()
    service.llm = FailingLlm()

    async def prepare_context(request):
        return PreparedChatContext(
            request=request,
            budget=RequestBudget(
                input_chars=len(request.message),
                input_tokens=3,
                message=request.message,
            ),
            safety=SafetyDecision(allowed=True),
            sanitized_input=SanitizedContent(text=request.message, redactions=[]),
            was_truncated=False,
            decision=RouteDecision(
                route="simple_chat",
                deployment="gpt-4o-mini",
                structured_output=False,
                allow_tools=False,
            ),
            prompt_selection=PromptSelection(
                route="simple_chat",
                system_prompt="You are an internal enterprise copilot.",
                version="v1",
                variant="control",
            ),
            history=[],
            retrieval_results=[],
            query_embedding=None,
            cache_entry=None,
        )

    service._prepare_chat_context = prepare_context
    request = ChatRequest(user_id="u1", session_id="s1", message="stream this")

    with caplog.at_level("ERROR"):
        chunks = [chunk async for chunk in service.stream_chat(request)]

    assert len(chunks) == 1
    assert '"type": "error"' in chunks[0]
    assert '"content": "llm failed"' in chunks[0]
    assert any(record.message == "stream_chat_failed" for record in caplog.records)
