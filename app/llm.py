import json
from collections.abc import AsyncIterator
from typing import Any

from openai import AsyncAzureOpenAI

from app.circuit_breaker import CircuitBreaker
from app.config import Settings
from app.schemas import ChatMessage, ChatRequest, JudgeVerdict, StructuredAnswer, UsageStats
from app.tools import ToolGateway


class AzureOpenAIService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.client: AsyncAzureOpenAI | None = None
        self.circuit_breaker = CircuitBreaker(
            failure_threshold=settings.llm_circuit_breaker_failure_threshold,
            reset_seconds=settings.llm_circuit_breaker_reset_seconds,
        )

    def _client(self) -> AsyncAzureOpenAI:
        if self.client is None:
            missing = []
            if not self.settings.azure_openai_endpoint:
                missing.append("AZURE_OPENAI_ENDPOINT")
            if not self.settings.azure_openai_api_key:
                missing.append("AZURE_OPENAI_API_KEY")
            if missing:
                raise RuntimeError(f"Missing Azure OpenAI configuration: {', '.join(missing)}")
            self.client = AsyncAzureOpenAI(
                api_key=self.settings.azure_openai_api_key,
                api_version=self.settings.azure_openai_api_version,
                azure_endpoint=self.settings.azure_openai_endpoint,
                timeout=self.settings.request_timeout_seconds,
            )
        return self.client

    def _messages(
        self,
        system_prompt: str,
        history: list[ChatMessage],
        user_message: str,
    ) -> list[dict[str, str]]:
        messages = [{"role": "system", "content": system_prompt}]
        messages.extend(message.model_dump(include={"role", "content"}) for message in history)
        messages.append({"role": "user", "content": user_message})
        return messages

    async def embed_text(self, text: str) -> list[float]:
        response = await self.circuit_breaker.call(
            lambda: self._client().embeddings.create(
                model=self.settings.azure_openai_embedding_deployment,
                input=text,
            )
        )
        return list(response.data[0].embedding)

    async def judge_answer(self, model: str, prompt: str) -> JudgeVerdict:
        response = await self.circuit_breaker.call(
            lambda: self._client().beta.chat.completions.parse(
                model=model,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You are a strict evaluator. "
                            "Return only the structured verdict."
                        ),
                    },
                    {
                        "role": "user",
                        "content": prompt,
                    },
                ],
                response_format=JudgeVerdict,
                temperature=0.0,
            )
        )
        parsed = response.choices[0].message.parsed
        return parsed or JudgeVerdict(score=0.0, reasoning="judge_parse_failure", passed=False)

    async def summarize_messages(self, messages: list[ChatMessage], model: str) -> str:
        content = "\n".join(f"{message.role}: {message.content}" for message in messages)
        response = await self.circuit_breaker.call(
            lambda: self._client().chat.completions.create(
                model=model,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "Summarize the conversation briefly. "
                            "Preserve unresolved asks and user intent."
                        ),
                    },
                    {
                        "role": "user",
                        "content": content,
                    },
                ],
                temperature=0.0,
            )
        )
        return response.choices[0].message.content or "Conversation summary unavailable."

    async def complete_text(
        self,
        deployment: str,
        system_prompt: str,
        history: list[ChatMessage],
        user_message: str,
        temperature: float = 0.0,
    ) -> tuple[str, UsageStats]:
        response = await self.circuit_breaker.call(
            lambda: self._client().chat.completions.create(
                model=deployment,
                messages=self._messages(system_prompt, history, user_message),
                temperature=temperature,
            )
        )
        choice = response.choices[0]
        usage = response.usage
        return (
            choice.message.content or "",
            UsageStats(
                prompt_tokens=usage.prompt_tokens if usage else 0,
                completion_tokens=usage.completion_tokens if usage else 0,
                total_tokens=usage.total_tokens if usage else 0,
            ),
        )

    async def complete_structured(
        self,
        deployment: str,
        system_prompt: str,
        history: list[ChatMessage],
        user_message: str,
        temperature: float = 0.0,
    ) -> tuple[StructuredAnswer, UsageStats]:
        response = await self.circuit_breaker.call(
            lambda: self._client().beta.chat.completions.parse(
                model=deployment,
                messages=self._messages(system_prompt, history, user_message),
                response_format=StructuredAnswer,
                temperature=temperature,
            )
        )
        choice = response.choices[0]
        usage = response.usage
        parsed = choice.message.parsed or StructuredAnswer(answer=choice.message.content or "")
        return (
            parsed,
            UsageStats(
                prompt_tokens=usage.prompt_tokens if usage else 0,
                completion_tokens=usage.completion_tokens if usage else 0,
                total_tokens=usage.total_tokens if usage else 0,
            ),
        )

    async def complete_with_tools(
        self,
        deployment: str,
        system_prompt: str,
        history: list[ChatMessage],
        user_message: str,
        tool_gateway: ToolGateway,
        request: ChatRequest,
        temperature: float = 0.0,
    ) -> tuple[str, list[dict[str, Any]], UsageStats]:
        messages = self._messages(system_prompt, history, user_message)
        initial = await self.circuit_breaker.call(
            lambda: self._client().chat.completions.create(
                model=deployment,
                messages=messages,
                tools=tool_gateway.definitions,
                tool_choice="auto",
                temperature=temperature,
            )
        )
        choice = initial.choices[0]
        tool_results: list[dict[str, Any]] = []
        assistant_message = choice.message
        if assistant_message.tool_calls:
            messages.append(assistant_message.model_dump())
            for tool_call in assistant_message.tool_calls:
                arguments = json.loads(tool_call.function.arguments)
                result = await tool_gateway.execute(tool_call.function.name, arguments, request)
                tool_results.append({"name": tool_call.function.name, "result": result})
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": result.get("trusted_content", json.dumps(result)),
                    }
                )
            final = await self.circuit_breaker.call(
                lambda: self._client().chat.completions.create(
                    model=deployment,
                    messages=messages,
                    temperature=temperature,
                )
            )
            final_choice = final.choices[0]
            usage = final.usage
            return (
                final_choice.message.content or "",
                tool_results,
                UsageStats(
                    prompt_tokens=usage.prompt_tokens if usage else 0,
                    completion_tokens=usage.completion_tokens if usage else 0,
                    total_tokens=usage.total_tokens if usage else 0,
                ),
            )

        usage = initial.usage
        return (
            assistant_message.content or "",
            tool_results,
            UsageStats(
                prompt_tokens=usage.prompt_tokens if usage else 0,
                completion_tokens=usage.completion_tokens if usage else 0,
                total_tokens=usage.total_tokens if usage else 0,
            ),
        )

    async def stream_text(
        self,
        deployment: str,
        system_prompt: str,
        history: list[ChatMessage],
        user_message: str,
        temperature: float = 0.0,
    ) -> AsyncIterator[str]:
        stream = self.circuit_breaker.stream(
            lambda: self._client().chat.completions.create(
                model=deployment,
                messages=self._messages(system_prompt, history, user_message),
                stream=True,
                temperature=temperature,
            )
        )
        async for chunk in stream:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta.content
            if delta:
                yield delta
