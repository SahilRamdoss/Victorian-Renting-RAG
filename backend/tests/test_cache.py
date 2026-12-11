from types import SimpleNamespace
from unittest.mock import MagicMock, call

import pytest

from backend.app.modules.chatbot.chatbot import cache as cache_module
from backend.app.modules.chatbot.cache import (
    CachingLayer,
    ExactMatchingCache,
    LFUTracker,
    SemanticCache,
)

VECTORS = {
    "alpha": [1.0, 0.0, 0.0, 0.0],
    "beta": [0.0, 1.0, 0.0, 0.0],
    "gamma": [0.0, 0.0, 1.0, 0.0],
    "delta": [0.0, 0.0, 0.0, 1.0],
    "alpha close": [0.99, 0.05, 0.0, 0.0],
    "beta close": [0.05, 0.99, 0.0, 0.0],
    "alpha far": [0.6, 0.8, 0.0, 0.0],
}


class FakeClock:
    def __init__(self, start=1000.0):
        self.now = start

    def time(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


@pytest.fixture
def clock(monkeypatch):
    fake = FakeClock()
    monkeypatch.setattr(cache_module, "time", fake)
    return fake


@pytest.fixture
def embedder():
    mock = MagicMock()
    mock.embed_query.side_effect = lambda query: VECTORS[query]
    return mock


@pytest.fixture
def embeddings_cls(monkeypatch, embedder):
    settings = SimpleNamespace(embedding_dim=4, embedding_model="test-embedding-model")
    cls = MagicMock(return_value=embedder)
    monkeypatch.setattr(cache_module, "get_settings", lambda: settings)
    monkeypatch.setattr(cache_module, "OpenAIEmbeddings", cls)
    return cls


@pytest.fixture
def semantic(embeddings_cls, clock):
    return SemanticCache(ttl_seconds=100, capacity=10, threshold=0.90)


class TestExactMatchingCache:
    def test_miss_on_empty_cache_returns_none(self, clock):
        cache = ExactMatchingCache()
        assert cache.get("anything") is None

    def test_set_then_get_returns_response_and_sources(self, clock):
        cache = ExactMatchingCache()
        cache.set("What is bond?", "A deposit.", ["doc1", "doc2"])
        assert cache.get("What is bond?") == ("A deposit.", ["doc1", "doc2"])

    def test_returns_tuple(self, clock):
        cache = ExactMatchingCache()
        cache.set("q", "r", [])
        assert isinstance(cache.get("q"), tuple)

    @pytest.mark.parametrize(
        "lookup",
        ["WHAT IS BOND?", "what is bond?", "  what is bond?  ", "\twhat is bond?\n", "What Is Bond?"],
    )
    def test_query_normalization(self, clock, lookup):
        cache = ExactMatchingCache()
        cache.set("what is bond?", "A deposit.", ["s"])
        assert cache.get(lookup) == ("A deposit.", ["s"])

    def test_internal_whitespace_is_not_collapsed(self, clock):
        cache = ExactMatchingCache()
        cache.set("what is bond", "r", [])
        assert cache.get("what  is  bond") is None

    def test_different_query_is_a_miss(self, clock):
        cache = ExactMatchingCache()
        cache.set("query one", "r", [])
        assert cache.get("query two") is None

    def test_set_overwrites_existing_entry(self, clock):
        cache = ExactMatchingCache()
        cache.set("q", "first", ["a"])
        cache.set("Q", "second", ["b"])
        assert cache.get("q") == ("second", ["b"])
        assert cache.stats["cached_entries"] == 1

    def test_empty_query_is_cacheable(self, clock):
        cache = ExactMatchingCache()
        cache.set("", "empty", [])
        assert cache.get("   ") == ("empty", [])

    def test_unicode_query(self, clock):
        cache = ExactMatchingCache()
        cache.set("¿Qué es la fianza?", "Un depósito.", ["fuente"])
        assert cache.get("¿QUÉ ES LA FIANZA?") == ("Un depósito.", ["fuente"])

    def test_empty_sources_are_preserved(self, clock):
        cache = ExactMatchingCache()
        cache.set("q", "r", [])
        assert cache.get("q") == ("r", [])

    def test_entry_valid_just_before_ttl(self, clock):
        cache = ExactMatchingCache(ttl_seconds=10)
        cache.set("q", "r", [])
        clock.advance(9.99)
        assert cache.get("q") == ("r", [])

    def test_entry_expires_at_ttl_boundary(self, clock):
        cache = ExactMatchingCache(ttl_seconds=10)
        cache.set("q", "r", [])
        clock.advance(10)
        assert cache.get("q") is None

    def test_expired_entry_is_removed(self, clock):
        cache = ExactMatchingCache(ttl_seconds=10)
        cache.set("q", "r", [])
        clock.advance(11)
        cache.get("q")
        assert cache.stats["cached_entries"] == 0

    def test_expired_entry_counts_as_miss(self, clock):
        cache = ExactMatchingCache(ttl_seconds=10)
        cache.set("q", "r", [])
        clock.advance(11)
        cache.get("q")
        stats = cache.stats
        assert stats["hits"] == 0
        assert stats["misses"] == 1

    def test_set_after_expiry_creates_fresh_entry(self, clock):
        cache = ExactMatchingCache(ttl_seconds=10)
        cache.set("q", "old", [])
        clock.advance(11)
        cache.set("q", "new", ["s"])
        assert cache.get("q") == ("new", ["s"])

    def test_set_refreshes_timestamp(self, clock):
        cache = ExactMatchingCache(ttl_seconds=10)
        cache.set("q", "r", [])
        clock.advance(8)
        cache.set("q", "r", [])
        clock.advance(8)
        assert cache.get("q") == ("r", [])

    def test_default_ttl_is_6000_seconds(self, clock):
        cache = ExactMatchingCache()
        cache.set("q", "r", [])
        clock.advance(5999)
        assert cache.get("q") is not None
        clock.advance(1)
        assert cache.get("q") is None

    def test_zero_ttl_expires_immediately(self, clock):
        cache = ExactMatchingCache(ttl_seconds=0)
        cache.set("q", "r", [])
        assert cache.get("q") is None

    def test_stats_initial_state(self, clock):
        assert ExactMatchingCache().stats == {
            "hits": 0,
            "misses": 0,
            "hit_rate": "0.0%",
            "cached_entries": 0,
        }

    def test_stats_after_hits_and_misses(self, clock):
        cache = ExactMatchingCache()
        cache.set("q", "r", [])
        cache.get("q")
        cache.get("q")
        cache.get("missing")
        stats = cache.stats
        assert stats["hits"] == 2
        assert stats["misses"] == 1
        assert stats["hit_rate"] == "66.7%"
        assert stats["cached_entries"] == 1

    def test_stats_hit_rate_fifty_percent(self, clock):
        cache = ExactMatchingCache()
        cache.set("q", "r", [])
        cache.get("q")
        cache.get("other")
        assert cache.stats["hit_rate"] == "50.0%"

    def test_stats_hit_rate_all_misses(self, clock):
        cache = ExactMatchingCache()
        cache.get("a")
        cache.get("b")
        assert cache.stats["hit_rate"] == "0.0%"

    def test_stats_hit_rate_all_hits(self, clock):
        cache = ExactMatchingCache()
        cache.set("q", "r", [])
        cache.get("q")
        assert cache.stats["hit_rate"] == "100.0%"

    def test_set_does_not_affect_hit_or_miss_counters(self, clock):
        cache = ExactMatchingCache()
        cache.set("a", "r", [])
        cache.set("b", "r", [])
        stats = cache.stats
        assert stats["hits"] == 0
        assert stats["misses"] == 0
        assert stats["cached_entries"] == 2

    def test_instances_do_not_share_state(self, clock):
        first = ExactMatchingCache()
        second = ExactMatchingCache()
        first.set("q", "r", [])
        assert second.get("q") is None


class TestLFUTracker:
    def test_evict_single_label(self):
        tracker = LFUTracker()
        tracker.add(1)
        assert tracker.evict() == 1

    def test_evict_oldest_among_ties(self):
        tracker = LFUTracker()
        for label in (1, 2, 3):
            tracker.add(label)
        assert tracker.evict() == 1

    def test_evict_prefers_lowest_frequency(self):
        tracker = LFUTracker()
        tracker.add(1)
        tracker.add(2)
        tracker.touch(1)
        assert tracker.evict() == 2

    def test_touch_raises_frequency_of_label(self):
        tracker = LFUTracker()
        tracker.add(1)
        tracker.add(2)
        tracker.add(3)
        tracker.touch(1)
        tracker.touch(1)
        tracker.touch(2)
        assert tracker.evict() == 3

    def test_touch_moves_min_frequency_when_bucket_empties(self):
        tracker = LFUTracker()
        tracker.add(1)
        tracker.touch(1)
        tracker.add(2)
        tracker.touch(2)
        assert tracker.evict() == 1

    def test_touch_keeps_recency_order_within_bucket(self):
        tracker = LFUTracker()
        tracker.add(1)
        tracker.add(2)
        tracker.touch(1)
        tracker.touch(2)
        assert tracker.evict() == 1

    def test_touch_unknown_label_raises(self):
        with pytest.raises(KeyError):
            LFUTracker().touch(99)

    def test_evicted_label_is_forgotten(self):
        tracker = LFUTracker()
        tracker.add(1)
        tracker.evict()
        with pytest.raises(KeyError):
            tracker.touch(1)

    def test_evict_on_empty_tracker_raises(self):
        with pytest.raises(KeyError):
            LFUTracker().evict()

    def test_remove_label_excludes_it_from_eviction(self):
        tracker = LFUTracker()
        tracker.add(1)
        tracker.add(2)
        tracker.remove(1)
        assert tracker.evict() == 2

    def test_remove_unknown_label_raises(self):
        with pytest.raises(KeyError):
            LFUTracker().remove(5)

    def test_remove_twice_raises(self):
        tracker = LFUTracker()
        tracker.add(1)
        tracker.remove(1)
        with pytest.raises(KeyError):
            tracker.remove(1)

    def test_removed_label_cannot_be_touched(self):
        tracker = LFUTracker()
        tracker.add(1)
        tracker.remove(1)
        with pytest.raises(KeyError):
            tracker.touch(1)

    def test_remove_from_middle_of_bucket_keeps_order(self):
        tracker = LFUTracker()
        for label in (1, 2, 3):
            tracker.add(label)
        tracker.remove(2)
        assert tracker.evict() == 1
        assert tracker.evict() == 3

    def test_add_after_evict_resets_min_frequency(self):
        tracker = LFUTracker()
        tracker.add(1)
        tracker.touch(1)
        tracker.add(2)
        assert tracker.evict() == 2
        tracker.add(3)
        assert tracker.evict() == 3

    def test_evict_sequence_follows_frequency_then_age(self):
        tracker = LFUTracker()
        for label in (1, 2, 3):
            tracker.add(label)
        tracker.touch(1)
        tracker.touch(1)
        tracker.touch(2)
        assert [tracker.evict(), tracker.evict(), tracker.evict()] == [3, 2, 1]

    def test_evict_after_removing_only_minimum_frequency_label(self):
        tracker = LFUTracker()
        tracker.add(1)
        tracker.add(2)
        tracker.touch(2)
        tracker.remove(1)
        assert tracker.evict() == 2

    def test_interleaved_operations(self):
        tracker = LFUTracker()
        tracker.add(10)
        tracker.add(20)
        tracker.touch(10)
        tracker.add(30)
        assert tracker.evict() == 20
        tracker.add(40)
        assert tracker.evict() == 30
        assert tracker.evict() == 40


class TestSemanticCache:
    def test_constructor_configures_embedder_from_settings(self, embeddings_cls):
        SemanticCache()
        embeddings_cls.assert_called_once_with(model="test-embedding-model")

    def test_get_on_empty_cache_returns_none_without_embedding(self, semantic, embedder):
        assert semantic.get("alpha") is None
        embedder.embed_query.assert_not_called()

    def test_get_on_empty_cache_does_not_count_a_miss(self, semantic):
        semantic.get("alpha")
        assert semantic.stats["misses"] == 0

    def test_set_embeds_the_query(self, semantic, embedder):
        semantic.set("alpha", "resp", ["s"])
        embedder.embed_query.assert_called_once_with("alpha")

    def test_set_then_get_identical_query_hits(self, semantic):
        semantic.set("alpha", "resp", ["s1", "s2"])
        assert semantic.get("alpha") == ("resp", ["s1", "s2"])

    def test_get_returns_tuple(self, semantic):
        semantic.set("alpha", "resp", [])
        assert isinstance(semantic.get("alpha"), tuple)

    def test_similar_query_above_threshold_hits(self, semantic):
        semantic.set("alpha", "resp", ["s"])
        assert semantic.get("alpha close") == ("resp", ["s"])

    def test_dissimilar_query_below_threshold_misses(self, semantic):
        semantic.set("alpha", "resp", ["s"])
        assert semantic.get("alpha far") is None

    def test_orthogonal_query_misses(self, semantic):
        semantic.set("alpha", "resp", [])
        assert semantic.get("beta") is None

    def test_returns_nearest_of_multiple_entries(self, semantic):
        semantic.set("alpha", "alpha response", ["a"])
        semantic.set("beta", "beta response", ["b"])
        semantic.set("gamma", "gamma response", ["g"])
        assert semantic.get("beta close") == ("beta response", ["b"])
        assert semantic.get("alpha close") == ("alpha response", ["a"])

    def test_high_threshold_rejects_close_match(self, embeddings_cls, clock):
        cache = SemanticCache(ttl_seconds=100, capacity=10, threshold=0.999)
        cache.set("alpha", "resp", [])
        assert cache.get("alpha close") is None

    def test_lower_threshold_accepts_close_match(self, embeddings_cls, clock):
        cache = SemanticCache(ttl_seconds=100, capacity=10, threshold=0.99)
        cache.set("alpha", "resp", [])
        assert cache.get("alpha close") == ("resp", [])

    def test_loose_threshold_accepts_moderate_match(self, embeddings_cls, clock):
        cache = SemanticCache(ttl_seconds=100, capacity=10, threshold=0.5)
        cache.set("alpha", "resp", [])
        assert cache.get("alpha far") == ("resp", [])

    def test_exact_vector_match_meets_default_threshold(self, embeddings_cls, clock):
        cache = SemanticCache()
        cache.set("beta", "resp", [])
        assert cache.get("beta") == ("resp", [])

    def test_entry_valid_at_ttl_boundary(self, semantic, clock):
        semantic.set("alpha", "resp", [])
        clock.advance(100)
        assert semantic.get("alpha") == ("resp", [])

    def test_entry_expires_after_ttl(self, semantic, clock):
        semantic.set("alpha", "resp", [])
        clock.advance(100.5)
        assert semantic.get("alpha") is None

    def test_expired_entry_is_removed_and_counts_as_miss(self, semantic, clock):
        semantic.set("alpha", "resp", [])
        clock.advance(101)
        semantic.get("alpha")
        stats = semantic.stats
        assert stats["cached_entries"] == 0
        assert stats["misses"] == 1
        assert stats["hits"] == 0

    def test_get_after_expiry_on_emptied_cache_returns_none(self, semantic, clock):
        semantic.set("alpha", "resp", [])
        clock.advance(101)
        semantic.get("alpha")
        assert semantic.get("alpha") is None

    def test_can_set_again_after_expiry(self, semantic, clock):
        semantic.set("alpha", "old", [])
        clock.advance(101)
        semantic.get("alpha")
        semantic.set("alpha", "new", ["s"])
        assert semantic.get("alpha") == ("new", ["s"])

    def test_expiry_of_one_entry_leaves_others_intact(self, semantic, clock):
        semantic.set("alpha", "alpha response", [])
        clock.advance(60)
        semantic.set("beta", "beta response", [])
        clock.advance(60)
        assert semantic.get("alpha") is None
        assert semantic.get("beta") == ("beta response", [])

    def test_stats_initial_state(self, semantic):
        assert semantic.stats == {
            "hits": 0,
            "misses": 0,
            "hit_rate": "0.0%",
            "cached_entries": 0,
        }

    def test_stats_track_hits_misses_and_entries(self, semantic):
        semantic.set("alpha", "resp", [])
        semantic.get("alpha")
        semantic.get("alpha close")
        semantic.get("beta")
        stats = semantic.stats
        assert stats["hits"] == 2
        assert stats["misses"] == 1
        assert stats["hit_rate"] == "66.7%"
        assert stats["cached_entries"] == 1

    def test_set_increases_entry_count(self, semantic):
        semantic.set("alpha", "r", [])
        semantic.set("beta", "r", [])
        assert semantic.stats["cached_entries"] == 2

    def test_capacity_is_never_exceeded(self, embeddings_cls, clock):
        cache = SemanticCache(capacity=2, threshold=0.9)
        for query in ("alpha", "beta", "gamma", "delta"):
            cache.set(query, f"{query} response", [])
        assert cache.stats["cached_entries"] == 2

    def test_eviction_removes_oldest_among_equal_frequency(self, embeddings_cls, clock):
        cache = SemanticCache(capacity=2, threshold=0.9)
        cache.set("alpha", "alpha response", [])
        cache.set("beta", "beta response", [])
        cache.set("gamma", "gamma response", [])
        assert cache.get("alpha") is None
        assert cache.get("beta") == ("beta response", [])
        assert cache.get("gamma") == ("gamma response", [])

    def test_eviction_keeps_frequently_used_entry(self, embeddings_cls, clock):
        cache = SemanticCache(capacity=2, threshold=0.9)
        cache.set("alpha", "alpha response", [])
        cache.set("beta", "beta response", [])
        assert cache.get("alpha") == ("alpha response", [])
        cache.set("gamma", "gamma response", [])
        assert cache.get("beta") is None
        assert cache.get("alpha") == ("alpha response", [])
        assert cache.get("gamma") == ("gamma response", [])

    def test_repeated_eviction_cycles(self, embeddings_cls, clock):
        cache = SemanticCache(capacity=2, threshold=0.9)
        for query in ("alpha", "beta", "gamma", "delta"):
            cache.set(query, f"{query} response", [])
        assert cache.get("alpha") is None
        assert cache.get("beta") is None
        assert cache.get("gamma") == ("gamma response", [])
        assert cache.get("delta") == ("delta response", [])

    def test_embedder_called_once_per_set_and_get(self, semantic, embedder):
        semantic.set("alpha", "resp", [])
        semantic.get("alpha")
        semantic.get("alpha close")
        assert embedder.embed_query.call_args_list == [
            call("alpha"),
            call("alpha"),
            call("alpha close"),
        ]

    def test_embedder_error_propagates_from_set(self, semantic, embedder):
        embedder.embed_query.side_effect = RuntimeError("embedding service down")
        with pytest.raises(RuntimeError, match="embedding service down"):
            semantic.set("alpha", "resp", [])

    def test_embedder_error_propagates_from_get(self, semantic, embedder):
        semantic.set("alpha", "resp", [])
        embedder.embed_query.side_effect = RuntimeError("embedding service down")
        with pytest.raises(RuntimeError, match="embedding service down"):
            semantic.get("alpha")

    def test_failed_embedding_does_not_add_entry(self, semantic, embedder):
        embedder.embed_query.side_effect = RuntimeError("boom")
        with pytest.raises(RuntimeError):
            semantic.set("alpha", "resp", [])
        assert semantic.stats["cached_entries"] == 0


class TestCachingLayerWithMocks:
    @pytest.fixture
    def parts(self, monkeypatch):
        exact_cls = MagicMock()
        semantic_cls = MagicMock()
        monkeypatch.setattr(cache_module, "ExactMatchingCache", exact_cls)
        monkeypatch.setattr(cache_module, "SemanticCache", semantic_cls)
        return exact_cls.return_value, semantic_cls.return_value

    def test_init_creates_both_caches(self, monkeypatch):
        exact_cls = MagicMock()
        semantic_cls = MagicMock()
        monkeypatch.setattr(cache_module, "ExactMatchingCache", exact_cls)
        monkeypatch.setattr(cache_module, "SemanticCache", semantic_cls)
        CachingLayer()
        exact_cls.assert_called_once_with()
        semantic_cls.assert_called_once_with()

    def test_set_writes_to_both_caches(self, parts):
        exact, semantic = parts
        layer = CachingLayer()
        layer.set("q", "r", ["s"])
        exact.set.assert_called_once_with(query="q", response="r", sources=["s"])
        semantic.set.assert_called_once_with(query="q", response="r", sources=["s"])

    def test_get_returns_exact_match_without_consulting_semantic(self, parts):
        exact, semantic = parts
        exact.get.return_value = ("exact response", ["e"])
        layer = CachingLayer()
        assert layer.get("q") == ("exact response", ["e"])
        exact.get.assert_called_once_with("q")
        semantic.get.assert_not_called()

    def test_get_falls_back_to_semantic_on_exact_miss(self, parts):
        exact, semantic = parts
        exact.get.return_value = None
        semantic.get.return_value = ("semantic response", ["s"])
        layer = CachingLayer()
        assert layer.get("q") == ("semantic response", ["s"])
        semantic.get.assert_called_once_with("q")

    def test_get_returns_none_when_both_miss(self, parts):
        exact, semantic = parts
        exact.get.return_value = None
        semantic.get.return_value = None
        assert CachingLayer().get("q") is None

    def test_stats_combines_both_caches(self, parts):
        exact, semantic = parts
        type(exact).stats = {"hits": 1}
        type(semantic).stats = {"hits": 2}
        assert CachingLayer().stats == {
            "Exact Match Cache": {"hits": 1},
            "Semantic Cache": {"hits": 2},
        }


class TestCachingLayerIntegration:
    @pytest.fixture
    def layer(self, embeddings_cls, clock):
        return CachingLayer()

    def test_get_on_empty_layer_returns_none(self, layer):
        assert layer.get("alpha") is None

    def test_exact_repeat_is_served(self, layer):
        layer.set("alpha", "resp", ["s"])
        assert layer.get("alpha") == ("resp", ["s"])

    def test_exact_normalized_repeat_is_served_by_exact_cache(self, layer, embedder):
        layer.set("alpha", "resp", ["s"])
        embedder.embed_query.reset_mock()
        assert layer.get("  ALPHA ") == ("resp", ["s"])
        embedder.embed_query.assert_not_called()

    def test_paraphrase_is_served_by_semantic_cache(self, layer):
        layer.set("alpha", "resp", ["s"])
        assert layer.get("alpha close") == ("resp", ["s"])

    def test_unrelated_query_misses_both(self, layer):
        layer.set("alpha", "resp", ["s"])
        assert layer.get("beta") is None

    def test_stats_reflect_traffic(self, layer):
        layer.set("alpha", "resp", ["s"])
        layer.get("alpha")
        layer.get("alpha close")
        stats = layer.stats
        assert stats["Exact Match Cache"]["hits"] == 1
        assert stats["Exact Match Cache"]["misses"] == 1
        assert stats["Exact Match Cache"]["cached_entries"] == 1
        assert stats["Semantic Cache"]["hits"] == 1
        assert stats["Semantic Cache"]["cached_entries"] == 1

    def test_exact_entry_survives_after_semantic_expiry_rules_differ(self, layer, clock):
        layer.set("alpha", "resp", [])
        clock.advance(101)
        assert layer.get("alpha") == ("resp", [])