#####################
## Cache LAYER
#####################

import hashlib
from typing import cast, Any
from app.core.config import get_settings
import numpy as np
from langchain_openai import OpenAIEmbeddings
import json
from app.core.redis_client import redis_client
import numpy as np
from redis.commands.search.field import VectorField, TextField
from redis.commands.search.index_definition import IndexDefinition, IndexType
from redis.commands.search.query import Query
from redis.exceptions import ResponseError
from redis.commands.search.result import Result
from app.core.config import get_settings

"""
In-memory cache with ttl (time-to-live)

In tru production environment, we should replace this with Redis for:
- Persistence across restarts
- Shared cache across multiple instances
- Built-in TTL management
"""

class CachingLayer:

    def __init__(self):
        self.__exact_match_cache = ExactMatchingCache(ttl_seconds=get_settings().cache_ttl_seconds)
        self.__semantic_cache = SemanticCache(ttl_seconds=get_settings().cache_ttl_seconds)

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
    PREFIX = "cache:exact:"

    def __init__(self, ttl_seconds: int = 6000):
        self.__ttl = ttl_seconds

    def __make_key(self, query: str) -> str:
        normalized = query.lower().strip()
        return self.PREFIX + hashlib.sha256(normalized.encode()).hexdigest()

    def get(self, query):
        raw = redis_client.get(self.__make_key(query))

        if raw is None:
            redis_client.incr("stats:exact:misses")
            return None

        redis_client.incr("stats:exact:hits")
        data = json.loads(raw)

        return data["response"], data["sources"]

    def set(self, query, response, sources):
        payload = json.dumps({"query": query, "response": response, "sources": sources})
        redis_client.set(self.__make_key(query), payload, ex=self.__ttl)

    @property
    def stats(self):
        hits = int(redis_client.get("stats:exact:hits") or 0)
        misses = int(redis_client.get("stats:exact:misses") or 0)
        total = hits + misses
        return {"hits": hits, "misses": misses,
                "hit_rate": f"{(hits / total if total else 0):.1%}"}


class SemanticCache:
    INDEX = "idx:cache:semantic"
    PREFIX = "cache:sem:"

    def __init__(self, ttl_seconds=6000, threshold=0.90):
        self.__ttl = ttl_seconds
        self.__threshold = threshold
        self.__embedder = OpenAIEmbeddings(model=get_settings().embedding_model)
        self.__create_index()

    def __create_index(self):
        try:
            redis_client.ft(self.INDEX).info()
        except ResponseError:
            redis_client.ft(self.INDEX).create_index(
                fields=[
                    TextField("response"),
                    VectorField("embedding", "HNSW", {
                        "TYPE": "FLOAT32",
                        "DIM": get_settings().embedding_dim,
                        "DISTANCE_METRIC": "COSINE",
                        "M": 16, "EF_CONSTRUCTION": 100,
                    }),
                ],
                definition=IndexDefinition(prefix=[self.PREFIX], index_type=IndexType.HASH),
            )

    def set(self, query, response, sources):
        emb = np.asarray(self.__embedder.embed_query(query), dtype=np.float32)
        key = self.PREFIX + hashlib.sha256(query.encode()).hexdigest()
        redis_client.hset(key, mapping={
            "query": query,
            "response": response,
            "sources": json.dumps(sources),
            "embedding": emb.tobytes(),
        })
        redis_client.expire(key, self.__ttl)

    def get(self, query):
        emb = np.asarray(self.__embedder.embed_query(query), dtype=np.float32)
        q = (Query("(*)=>[KNN 1 @embedding $vec AS dist]")
             .return_fields("response", "sources", "dist")   # not "embedding": it's binary
             .dialect(2))
        res = cast(Result, redis_client.ft(self.INDEX).search(q, query_params={"vec": emb.tobytes()}))
        if not res.docs or 1 - float(res.docs[0].dist) < self.__threshold:
            redis_client.incr("stats:semantic:misses")
            return None
        redis_client.incr("stats:semantic:hits")
        doc = res.docs[0]
        return doc.response, json.loads(doc.sources)

    @property
    def stats(self) -> dict:
        """Cache performance statistics"""
        hits, misses = redis_client.mget("stats:semantic:hits", "stats:semantic:misses")
        hits, misses = int(hits or 0), int(misses or 0)
        total = hits + misses
        hit_rate = hits / total if total > 0 else 0.0

        try:
            info = cast(dict[str, Any], redis_client.ft(self.INDEX).info())
            cached_entries = int(info["num_docs"])
        except (ResponseError, KeyError):
            cached_entries = 0

        return {
            "hits": hits,
            "misses": misses,
            "hit_rate": f"{hit_rate:.1%}",
            "cached_entries": cached_entries,
        }