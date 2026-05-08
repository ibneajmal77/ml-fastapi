from dataclasses import dataclass
from pathlib import Path

from app.router_learning import LearnedRouterModel
from app.schemas import ChatRequest


@dataclass(slots=True)
class RouteDecision:
    route: str
    deployment: str
    structured_output: bool
    allow_tools: bool
    source: str = "rules"
    confidence: float = 1.0


class RequestRouter:
    def __init__(
        self,
        large_model: str,
        small_model: str,
        enable_learned_router: bool = False,
        model_path: str = "",
    ) -> None:
        self.large_model = large_model
        self.small_model = small_model
        self.enable_learned_router = enable_learned_router
        self.learned_model = self._load_learned_model(model_path) if enable_learned_router else None

    @staticmethod
    def _load_learned_model(model_path: str) -> LearnedRouterModel | None:
        if not model_path or not Path(model_path).exists():
            return None
        return LearnedRouterModel.load(model_path)

    def decide(self, request: ChatRequest) -> RouteDecision:
        if self.learned_model is not None:
            predicted_route, confidence = self.learned_model.predict(request)
            if confidence >= 0.55:
                return self._decision_for_route(predicted_route, source="learned", confidence=confidence)
        return self._rule_decision(request)

    def _rule_decision(self, request: ChatRequest) -> RouteDecision:
        text = request.message.lower()
        needs_structure = any(token in text for token in ["json", "extract", "structured", "schema"])
        needs_tools = request.use_tools and any(
            token in text for token in ["calendar", "crm", "search", "email", "directory", "ticket"]
        )
        is_simple = len(request.message) < 280 and not needs_structure and not needs_tools

        if needs_tools:
            return self._decision_for_route("tool_use", source="rules")
        if needs_structure:
            return self._decision_for_route("structured_extraction", source="rules")
        if is_simple:
            return self._decision_for_route("simple_chat", source="rules")
        return self._decision_for_route("general_chat", source="rules")

    def _decision_for_route(self, route: str, source: str, confidence: float = 1.0) -> RouteDecision:
        if route == "tool_use":
            return RouteDecision(
                route=route,
                deployment=self.large_model,
                structured_output=False,
                allow_tools=True,
                source=source,
                confidence=confidence,
            )
        if route == "structured_extraction":
            return RouteDecision(
                route=route,
                deployment=self.large_model,
                structured_output=True,
                allow_tools=False,
                source=source,
                confidence=confidence,
            )
        if route == "simple_chat":
            return RouteDecision(
                route=route,
                deployment=self.small_model,
                structured_output=False,
                allow_tools=False,
                source=source,
                confidence=confidence,
            )
        return RouteDecision(
            route="general_chat",
            deployment=self.large_model,
            structured_output=False,
            allow_tools=False,
            source=source,
            confidence=confidence,
        )
