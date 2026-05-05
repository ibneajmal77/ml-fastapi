from app.cache import SemanticCache


def test_cache_policy_skips_tool_results():
    cache = SemanticCache(
        redis_client=None,
        ttl_seconds=60,
        similarity_threshold=0.9,
        corpus_version="test-v1",
        max_candidates=10,
    )
    assert cache.should_cache("general_chat", [], 0.01) is True
    assert cache.should_cache("tool_use", [{"name": "enterprise_search"}], 0.01) is False
    assert cache.should_cache("structured_extraction", [], 0.01) is False
