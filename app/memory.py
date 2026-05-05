from collections.abc import Sequence

from redis.asyncio import Redis

from app.schemas import ChatMessage
from app.versioning import namespaced_key


class ConversationMemory:
    def __init__(self, redis_client: Redis, ttl_seconds: int, max_turns: int, summarizer=None) -> None:
        self.redis = redis_client
        self.ttl_seconds = ttl_seconds
        self.max_turns = max_turns
        self.summarizer = summarizer

    def _key(self, user_id: str, session_id: str) -> str:
        return namespaced_key("memory", user_id, session_id)

    async def get_messages(self, user_id: str, session_id: str) -> list[ChatMessage]:
        raw_items = await self.redis.lrange(self._key(user_id, session_id), 0, -1)
        messages = [ChatMessage.model_validate_json(item) for item in raw_items]
        return messages

    async def append_messages(
        self,
        user_id: str,
        session_id: str,
        messages: Sequence[ChatMessage],
    ) -> None:
        if not messages:
            return
        key = self._key(user_id, session_id)
        payload = [message.model_dump_json() for message in messages]
        async with self.redis.pipeline(transaction=True) as pipe:
            await pipe.rpush(key, *payload)
            await pipe.expire(key, self.ttl_seconds)
            await pipe.ltrim(key, -(self.max_turns * 2), -1)
            await pipe.execute()

    async def summarize_if_needed(self, user_id: str, session_id: str) -> None:
        key = self._key(user_id, session_id)
        count = await self.redis.llen(key)
        if count <= self.max_turns:
            return
        items = await self.redis.lrange(key, 0, -1)
        if len(items) < 4:
            return
        parsed = [ChatMessage.model_validate_json(item) for item in items]
        older_messages = parsed[: max(0, len(parsed) - (self.max_turns - 1))]
        recent_payload = items[-self.max_turns + 1 :]
        if self.summarizer is not None:
            summary_text = await self.summarizer(older_messages)
        else:
            summary_text = "Conversation summary: older turns were truncated."
        summary = ChatMessage(
            role="system",
            content=summary_text,
        )
        async with self.redis.pipeline(transaction=True) as pipe:
            await pipe.delete(key)
            await pipe.rpush(key, summary.model_dump_json(), *recent_payload)
            await pipe.expire(key, self.ttl_seconds)
            await pipe.execute()
