import asyncio

from app.memory import ConversationMemory
from app.schemas import ChatMessage


class FakePipeline:
    def __init__(self, redis):
        self.redis = redis
        self.ops = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def rpush(self, key, *values):
        self.ops.append(("rpush", key, values))

    async def expire(self, key, ttl):
        self.ops.append(("expire", key, ttl))

    async def ltrim(self, key, start, end):
        self.ops.append(("ltrim", key, start, end))

    async def delete(self, key):
        self.ops.append(("delete", key))

    async def execute(self):
        for op in self.ops:
            name = op[0]
            if name == "rpush":
                _, key, values = op
                self.redis.data.setdefault(key, []).extend(values)
            elif name == "expire":
                continue
            elif name == "ltrim":
                _, key, start, end = op
                values = self.redis.data.get(key, [])
                if start < 0:
                    start = max(len(values) + start, 0)
                if end < 0:
                    end = len(values) + end
                self.redis.data[key] = values[start : end + 1]
            elif name == "delete":
                _, key = op
                self.redis.data[key] = []


class FakeRedis:
    def __init__(self):
        self.data = {}

    def pipeline(self, transaction=True):
        return FakePipeline(self)

    async def lrange(self, key, start, end):
        values = self.data.get(key, [])
        if end == -1:
            end = len(values) - 1
        return values[start : end + 1]

    async def llen(self, key):
        return len(self.data.get(key, []))


def test_memory_summary_replaces_older_turns_with_summary():
    redis = FakeRedis()
    memory = ConversationMemory(redis_client=redis, ttl_seconds=60, max_turns=4)

    async def run():
        await memory.append_messages(
            "u1",
            "s1",
            [
                ChatMessage(role="user", content="Question one"),
                ChatMessage(role="assistant", content="Answer one"),
                ChatMessage(role="user", content="Question two"),
                ChatMessage(role="assistant", content="Answer two"),
                ChatMessage(role="user", content="Question three"),
                ChatMessage(role="assistant", content="Answer three"),
            ],
        )
        await memory.summarize_if_needed("u1", "s1")
        messages = await memory.get_messages("u1", "s1")
        assert messages[0].role == "system"
        assert "Conversation summary" in messages[0].content
        assert len(messages) <= 4

    asyncio.run(run())
