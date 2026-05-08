from app.router import RequestRouter
from app.schemas import ChatRequest


def _router(enable_learned_router: bool = False) -> RequestRouter:
    return RequestRouter(
        large_model="gpt-4o",
        small_model="gpt-4o-mini",
        enable_learned_router=enable_learned_router,
    )


def test_router_uses_small_model_for_simple_requests():
    router = _router()
    request = ChatRequest(user_id="u1", session_id="s1", message="Summarize this in one line.")
    decision = router.decide(request)
    assert decision.route == "simple_chat"
    assert decision.deployment == "gpt-4o-mini"


def test_router_routes_structured_extraction_requests_to_large_model():
    router = _router()
    request = ChatRequest(user_id="u1", session_id="s1", message="Return this as JSON.")
    decision = router.decide(request)
    assert decision.route == "structured_extraction"
    assert decision.deployment == "gpt-4o"
    assert decision.structured_output is True
    assert decision.allow_tools is False


def test_router_routes_tool_requests_to_large_model_with_tools_enabled():
    router = _router()
    request = ChatRequest(user_id="u1", session_id="s1", message="Check my calendar tomorrow.")
    decision = router.decide(request)
    assert decision.route == "tool_use"
    assert decision.deployment == "gpt-4o"
    assert decision.allow_tools is True


def test_router_uses_general_chat_for_long_unstructured_requests():
    router = _router()
    message = "Explain the account planning context. " * 12
    request = ChatRequest(user_id="u1", session_id="s1", message=message)
    decision = router.decide(request)
    assert decision.route == "general_chat"
    assert decision.deployment == "gpt-4o"


def test_router_falls_back_to_rules_when_learned_confidence_is_low():
    class LowConfidenceModel:
        def predict(self, request):
            return "tool_use", 0.54

    router = _router(enable_learned_router=True)
    router.learned_model = LowConfidenceModel()
    request = ChatRequest(user_id="u1", session_id="s1", message="Summarize this in one line.")
    decision = router.decide(request)
    assert decision.route == "simple_chat"
    assert decision.source == "rules"


def test_router_uses_learned_route_when_confidence_is_high():
    class HighConfidenceModel:
        def predict(self, request):
            return "structured_extraction", 0.91

    router = _router(enable_learned_router=True)
    router.learned_model = HighConfidenceModel()
    request = ChatRequest(user_id="u1", session_id="s1", message="Summarize this in one line.")
    decision = router.decide(request)
    assert decision.route == "structured_extraction"
    assert decision.source == "learned"
    assert decision.confidence == 0.91


def test_router_does_not_load_learned_model_when_disabled(monkeypatch):
    def fail_load(model_path):
        raise AssertionError("learned model should not load")

    monkeypatch.setattr(RequestRouter, "_load_learned_model", staticmethod(fail_load))
    router = RequestRouter(
        large_model="gpt-4o",
        small_model="gpt-4o-mini",
        enable_learned_router=False,
        model_path="models/router.joblib",
    )
    request = ChatRequest(user_id="u1", session_id="s1", message="Summarize this in one line.")
    decision = router.decide(request)
    assert decision.route == "simple_chat"
    assert decision.source == "rules"
