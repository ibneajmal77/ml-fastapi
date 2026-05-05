from fastapi.testclient import TestClient

from app.main import app, get_service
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
                body = "".join(chunk.decode() if isinstance(chunk, bytes) else chunk for chunk in response.iter_text())
        assert response.status_code == 200
        assert 'data: {"type":"token","content":"hello"}' in body
        assert 'data: {"type":"done","data":{"answer":"hello world"}}' in body
    finally:
        app.dependency_overrides.clear()
