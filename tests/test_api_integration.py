from fastapi.testclient import TestClient

from app.main import app, get_service
from tests.support import FakeService


def test_chat_endpoint_returns_response():
    service = FakeService()
    app.dependency_overrides[get_service] = lambda: service
    try:
        with TestClient(app) as client:
            response = client.post(
                "/v1/chat",
                json={
                    "user_id": "u1",
                    "session_id": "s1",
                    "message": "hello",
                },
            )
        assert response.status_code == 200
        assert response.json()["answer"] == "test answer"
        assert response.headers["x-request-id"]
        _, forwarded_request = service.calls[0]
        assert forwarded_request.user_id == "principal-123"
        assert forwarded_request.tenant_id == "test-tenant"
    finally:
        app.dependency_overrides.clear()
