from __future__ import annotations

import logging
import random
import time
from contextlib import suppress
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any

from app.config import Settings

LOGGER = logging.getLogger(__name__)
_SPAN_STACK: ContextVar[tuple["TraceSpan", ...]] = ContextVar("rag_trace_span_stack", default=())


@dataclass
class TraceSpan:
    tracer: "TraceManager"
    name: str
    input_payload: Any = None
    metadata: dict[str, Any] | None = None
    kind: str = "span"
    _started_at: float = field(init=False, default=0.0)
    _token: Any = field(init=False, default=None)
    _langfuse_node: Any = field(init=False, default=None)
    _output_payload: Any = field(init=False, default=None)
    _status_message: str | None = field(init=False, default=None)

    def __enter__(self) -> "TraceSpan":
        self._started_at = time.perf_counter()
        stack = _SPAN_STACK.get()
        self._token = _SPAN_STACK.set(stack + (self,))
        self._langfuse_node = self.tracer._begin_node(
            parent=stack[-1] if stack else None,
            name=self.name,
            kind=self.kind,
            input_payload=self.input_payload,
            metadata=self.metadata or {},
        )
        return self

    def annotate(self, *, output: Any = None, metadata: dict[str, Any] | None = None) -> None:
        if output is not None:
            self._output_payload = output
        if metadata:
            merged = dict(self.metadata or {})
            merged.update(metadata)
            self.metadata = merged

    def mark(self, message: str) -> None:
        self._status_message = message

    def __exit__(self, exc_type, exc, _tb) -> None:
        duration_ms = round((time.perf_counter() - self._started_at) * 1000.0, 2)
        outcome = "error" if exc is not None else "success"
        details = {
            "span": self.name,
            "kind": self.kind,
            "duration_ms": duration_ms,
            "outcome": outcome,
        }
        if self._status_message:
            details["status_message"] = self._status_message
        if exc is not None:
            details["error"] = str(exc)
        if self.metadata:
            details["metadata"] = self.metadata
        LOGGER.info("trace_span_finished", extra={"extra_fields": details})
        self.tracer._finish_node(
            node=self._langfuse_node,
            output_payload=self._output_payload,
            metadata=self.metadata or {},
            error=str(exc) if exc is not None else None,
            duration_ms=duration_ms,
        )
        if self._token is not None:
            _SPAN_STACK.reset(self._token)


class TraceManager:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client: Any = None
        if not settings.enable_langfuse:
            return
        if random.random() > settings.tracing_sample_rate:
            return
        try:
            from langfuse import Langfuse

            self._client = Langfuse(
                public_key=settings.langfuse_public_key,
                secret_key=settings.langfuse_secret_key,
                host=settings.langfuse_host,
            )
        except Exception as exc:
            LOGGER.warning(
                "langfuse_init_failed",
                extra={"extra_fields": {"error": str(exc), "host": settings.langfuse_host}},
            )

    def span(
        self,
        name: str,
        *,
        input_payload: Any = None,
        metadata: dict[str, Any] | None = None,
        kind: str = "span",
    ) -> TraceSpan:
        return TraceSpan(
            tracer=self,
            name=name,
            input_payload=input_payload,
            metadata=metadata,
            kind=kind,
        )

    async def flush(self) -> None:
        if self._client is None:
            return
        with suppress(Exception):
            result = self._client.flush()
            if hasattr(result, "__await__"):
                await result

    def _begin_node(
        self,
        *,
        parent: TraceSpan | None,
        name: str,
        kind: str,
        input_payload: Any,
        metadata: dict[str, Any],
    ) -> Any:
        if self._client is None:
            return None
        try:
            if parent is None:
                if kind == "generation" and hasattr(self._client, "generation"):
                    return self._client.generation(name=name, input=input_payload, metadata=metadata)
                if hasattr(self._client, "trace"):
                    return self._client.trace(name=name, input=input_payload, metadata=metadata)
                return None

            holder = parent._langfuse_node
            if holder is None:
                return None
            if kind == "generation" and hasattr(holder, "generation"):
                return holder.generation(name=name, input=input_payload, metadata=metadata)
            if hasattr(holder, "span"):
                return holder.span(name=name, input=input_payload, metadata=metadata)
        except Exception as exc:
            LOGGER.warning(
                "langfuse_span_start_failed",
                extra={"extra_fields": {"span": name, "error": str(exc)}},
            )
        return None

    def _finish_node(
        self,
        *,
        node: Any,
        output_payload: Any,
        metadata: dict[str, Any],
        error: str | None,
        duration_ms: float,
    ) -> None:
        if node is None:
            return
        try:
            payload = dict(metadata)
            payload["duration_ms"] = duration_ms
            if hasattr(node, "update"):
                update_kwargs = {"metadata": payload}
                if output_payload is not None:
                    update_kwargs["output"] = output_payload
                if error is not None:
                    update_kwargs["status_message"] = error
                node.update(**update_kwargs)
            if hasattr(node, "end"):
                node.end()
        except Exception as exc:
            LOGGER.warning(
                "langfuse_span_finish_failed",
                extra={"extra_fields": {"error": str(exc)}},
            )
