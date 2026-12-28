import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import numpy as np
import pytest
from redis.exceptions import ResponseError

from app.modules.chatbot import cache


class FakeRedis:
    """The few string/hash commands the cache uses; search (ft) is a mock."""
    def __init__(self):
        self.store, self.ttl, self.index = {}, {}, MagicMock()

    def get(self, key):
        return self.store.get(key)

    def set(self, key, value, ex=None):
        self.store[key], self.ttl[key] = value, ex

    def incr(self, key):
        self.store[key] = int(self.store.get(key, 0)) + 1

    def mget(self, *keys):
        return [self.store.get(k) for k in keys]

    def hset(self, key, mapping):
        self.store[key] = dict(mapping)

    def expire(self, key, seconds):
        self.ttl[key] = seconds

    def ft(self, name):
        return self.index


@pytest.fixture
def redis(monkeypatch):
    fake = FakeRedis()
    monkeypatch.setattr(cache, "redis_client", fake)
    return fake


@pytest.fixture
def embedder(monkeypatch):
    mock = MagicMock()
    mock.embed_query.return_value = [0.1, 0.2, 0.3]
    monkeypatch.setattr(cache, "OpenAIEmbeddings", lambda **_: mock)
    monkeypatch.setattr(cache, "get_settings",
                        lambda: SimpleNamespace(embedding_model="m", embedding_dim=3,
                                                cache_ttl_seconds=300))
    return mock


def search_result(redis, dist=None):
    docs = [] if dist is None else [
        SimpleNamespace(response="cached", sources=json.dumps(["u1"]), dist=str(dist))]
    redis.index.search.return_value = SimpleNamespace(docs=docs)


class TestExactCache:
    def test_round_trip_with_ttl(self, redis):
        c = cache.ExactMatchingCache(ttl_seconds=60)
        c.set("Q", "A", ["u"])
        assert c.get("Q") == ("A", ["u"])
        assert list(redis.ttl.values()) == [60]

    def test_key_ignores_case_and_outer_whitespace(self, redis):
        c = cache.ExactMatchingCache()
        c.set("  What is a Bond? ", "A", [])
        assert c.get("what is a bond?") == ("A", [])
        assert c.get("what is a  bond?") is None

    def test_stats(self, redis):
        c = cache.ExactMatchingCache()
        assert c.stats == {"hits": 0, "misses": 0, "hit_rate": "0.0%"}
        c.set("q", "a", [])
        c.get("q")
        c.get("other")
        c.get("another")
        assert c.stats == {"hits": 1, "misses": 2, "hit_rate": "33.3%"}


class TestSemanticCache:
    def test_existing_index_is_not_recreated(self, redis, embedder):
        cache.SemanticCache()
        redis.index.create_index.assert_not_called()

    def test_missing_index_is_created(self, redis, embedder):
        redis.index.info.side_effect = ResponseError("Unknown index name")
        cache.SemanticCache()
        redis.index.create_index.assert_called_once()
        fields = redis.index.create_index.call_args.kwargs["fields"]
        assert [f.name for f in fields] == ["response", "embedding"]

    def test_set_stores_float32_embedding_with_ttl(self, redis, embedder):
        cache.SemanticCache(ttl_seconds=30).set("q", "a", ["u"])
        (key, value), = redis.store.items()
        assert key.startswith(cache.SemanticCache.PREFIX)
        assert (value["query"], value["response"]) == ("q", "a")
        assert json.loads(value["sources"]) == ["u"]
        np.testing.assert_allclose(np.frombuffer(value["embedding"], np.float32), [0.1, 0.2, 0.3])
        assert redis.ttl[key] == 30

    @pytest.mark.parametrize("dist, hit", [(0.0, True), (0.25, True), (0.26, False), (None, False)])
    def test_get_applies_similarity_threshold(self, redis, embedder, dist, hit):
        search_result(redis, dist)
        c = cache.SemanticCache(threshold=0.75)
        assert c.get("q") == (("cached", ["u1"]) if hit else None)
        counter = "stats:semantic:hits" if hit else "stats:semantic:misses"
        assert redis.store == {counter: 1}

    def test_stats(self, redis, embedder):
        redis.store.update({"stats:semantic:hits": "3", "stats:semantic:misses": "1"})
        redis.index.info.return_value = {"num_docs": "5"}
        assert cache.SemanticCache().stats == {
            "hits": 3, "misses": 1, "hit_rate": "75.0%", "cached_entries": 5}

    def test_stats_without_index(self, redis, embedder):
        c = cache.SemanticCache()
        redis.index.info.side_effect = ResponseError("gone")
        assert c.stats["cached_entries"] == 0
        assert c.stats["hit_rate"] == "0.0%"


class TestCachingLayer:
    def test_exact_hit_skips_embedding(self, redis, embedder):
        layer = cache.CachingLayer()
        layer.set("q", "a", ["u"])
        embedder.embed_query.reset_mock()
        assert layer.get("q") == ("a", ["u"])
        embedder.embed_query.assert_not_called()

    def test_falls_back_to_semantic(self, redis, embedder):
        search_result(redis, 0.01)
        assert cache.CachingLayer().get("paraphrase") == ("cached", ["u1"])
        embedder.embed_query.assert_called_once_with("paraphrase")

    def test_stats_reports_both(self, redis, embedder):
        redis.index.info.return_value = {"num_docs": 0}
        assert set(cache.CachingLayer().stats) == {"Exact Match Cache", "Semantic Cache"}
