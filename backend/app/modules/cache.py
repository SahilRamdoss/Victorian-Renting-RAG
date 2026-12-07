#####################
## Cache LAYER
#####################

import hashlib
import time
from typing import Optional
from app.core.config import get_settings
import hnswlib
from collections import defaultdict, OrderedDict
import numpy as np
from langchain_openai import OpenAIEmbeddings

"""
In-memory cache with ttl (time-to-live)

In tru production environment, we should replace this with Redis for:
- Persistence across restarts
- Shared cache across multiple instances
- Built-in TTL management
"""

class CachingLayer:

    def __init__(self):
        self.__exact_match_cache = ExactMatchingCache()
        self.__semantic_cache = SemanticCache()

    def set(self, query: str, response: str, sources: list[str]):
        self.__exact_match_cache.set(query=query, response=response, sources=sources)
        self.__semantic_cache.set(query=query, response=response, sources=sources)

    def get(self, query: str):
        """Run exact match cache, with semantic cache as fallback"""
        match = self.__exact_match_cache.get(query)
        if match:
            return match

        return self.__semantic_cache.get(query)

    @property
    def stats(self) -> dict:
        return {
            "Exact Match Cache": self.__exact_match_cache.stats,
            "Semantic Cache": self.__semantic_cache.stats
        }

class ExactMatchingCache:

    def __init__(self, ttl_seconds: int = 6000):
        self.__ttl = ttl_seconds
        self.__cache: dict[str, dict] = {}
        self.__hits = 0
        self.__misses = 0

    def __make_key(self, query: str) -> str:
        """We create the key by hashing the normalized query itself"""
        normalized_query = query.lower().strip()
        return hashlib.sha256(normalized_query.encode()).hexdigest()

    def get(self, query: str) -> Optional[tuple[str, list[str]]]:
        """
        Get cached response if it exists and has not expired yet.
        Returns None on cache miss
        """

        key = self.__make_key(query)

        if key in self.__cache:
            entry = self.__cache[key]

            if time.time() - entry["timestamp"] < self.__ttl:
                self.__hits += 1
                return entry["response"], entry["sources"]
            else:
                del self.__cache[key]

        self.__misses +=1
        return None

    def set(self, query: str, response: str, sources: list[str]) -> None:
        """Cache a response"""
        key = self.__make_key(query)
        self.__cache[key] = {
            "query": query,
            "response": response,
            "sources": sources,
            "timestamp": time.time()
        }

    @property
    def stats(self) -> dict:
        """Cache performance statistics"""
        total = self.__hits + self.__misses
        hit_rate = self.__hits / total if total > 0 else 0.0
        return {
            "hits": self.__hits,
            "misses": self.__misses,
            "hit_rate": f"{hit_rate:.1%}",
            "cached_entries": len(self.__cache)
        }


class SemanticCache:

    def __init__(self, ttl_seconds: int = 6000, capacity: int = 10000, threshold: float = 0.90, ef_s: int = 100, ef_c: int = 100, max_neighbours: int = 16):
        self.__capacity = capacity
        self.__threshold = threshold
        self.__ttl = ttl_seconds
        self.__index = hnswlib.Index(space='cosine', dim=get_settings().embedding_dim)
        self.__index.init_index(max_elements=self.__capacity, ef_construction=100, allow_replace_deleted=True)
        self.__index.set_ef(ef_s)
        self.__embedder = OpenAIEmbeddings(model=get_settings().embedding_model)
        self.__cache = {}
        self.__lfu = LFUTracker()
        self.__next_label = 0
        self.__hits = 0
        self.__miss = 0

    def set(self, query: str, response: str, sources: list[str]) -> None:
        """Cache a response"""

        embedding = np.asarray(self.__embedder.embed_query(query), dtype=np.float32)
        replace = False
        if len(self.__cache) >= self.__capacity:
            victim = self.__lfu.evict()
            self.__index.mark_deleted(victim)
            self.__cache.pop(victim)
            replace = True

        label = self.__next_label
        self.__next_label += 1

        self.__cache[label] = {
            "query": query,
            "response": response,
            "sources": sources,
            "timestamp": time.time()
        }

        self.__index.add_items(embedding.reshape(1,-1), [label], replace_deleted=replace)
        self.__lfu.add(label)

    def get(self, query: str) -> Optional[tuple[str,list[str]]]:
        if not self.__cache:
            return None

        embedding = np.asarray(self.__embedder.embed_query(query), dtype=np.float32)
        labels, distances = self.__index.knn_query(embedding.reshape(1,-1), k=1)
        label, dist = int(labels[0][0]), float(distances[0][0])

        if 1 - dist < self.__threshold:
            self.__miss +=1
            return None

        entry = self.__cache[label]
        if time.time() - entry["timestamp"] > self.__ttl:
            self.__lfu.remove(label)
            self.__index.mark_deleted(label)
            del self.__cache[label]
            self.__miss +=1
            return None

        self.__lfu.touch(label)
        self.__hits += 1
        return entry["response"], entry["sources"]

    @property
    def stats(self) -> dict:
        """Cache performance statistics"""
        total = self.__hits + self.__miss
        hit_rate = self.__hits / total if total > 0 else 0.0
        return {
            "hits": self.__hits,
            "misses": self.__miss,
            "hit_rate": f"{hit_rate:.1%}",
            "cached_entries": len(self.__cache)
        }


class LFUTracker:

    def __init__(self):
        self.__freq_of = {}
        self.__buckets = defaultdict(OrderedDict)
        self.__min_freq = 0

    def add(self, label: int) -> None:
        self.__freq_of[label] = 1
        self.__buckets[1][label] = None
        self.__min_freq = 1

    def touch(self, label: int) -> None:
        freq = self.__freq_of[label]
        del self.__buckets[freq][label]
        if not self.__buckets[freq]:
            del self.__buckets[freq]
            if self.__min_freq == freq:
                self.__min_freq +=1

        self.__freq_of[label] = freq + 1
        self.__buckets[freq + 1][label] = None

    def evict(self) -> int:
        """Remove and return the least frequently used label (oldest among ties)"""
        bucket = self.__buckets[self.__min_freq]
        label, _ = bucket.popitem(last=False)
        if not bucket:
            del self.__buckets[self.__min_freq]
            self.__min_freq = min(self.__buckets, default=0)
        del self.__freq_of[label]
        return label

    def remove(self, label: int) -> None:
        freq = self.__freq_of.pop(label)
        del self.__buckets[freq][label]
        if not self.__buckets[freq]:
            del self.__buckets[freq]
            if self.__min_freq == freq:
                self.__min_freq = min(self.__buckets, default=0)