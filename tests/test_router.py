from app.router import RequestRouter
from app.schemas import ChatRequest


def test_router_uses_small_model_for_simple_requests():
    router = RequestRouter(large_model="gpt-4o", small_model="gpt-4o-mini")
    request = ChatRequest(user_id="u1", session_id="s1", message="Summarize this in one line.")
    decision = router.decide(request)
    assert decision.route == "simple_chat"
    assert decision.deployment == "gpt-4o-mini"
