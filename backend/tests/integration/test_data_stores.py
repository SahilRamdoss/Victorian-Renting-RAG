"""Vector search, cascades, the Redis caches and the status endpoints."""
import pytest
from sqlalchemy import func, select, text

from app.models import Chunk, Conversation, Message, MessageSource, Role, User

from .fakes import unit_vector


def test_vector_search_returns_the_four_nearest_chunks(signed_in, documents, llm):
    llm.vectors["q"] = unit_vector(1, 0)
    # similarity to the query falls as i rises
    documents(*[(f"u{i}", unit_vector(1, i * 0.5)) for i in (5, 2, 0, 4, 1, 3)])
    r = signed_in().post("/chat", json={"query": "q"})
    assert sorted(r.json()["sources"]) == ["u0", "u1", "u2", "u3"]


def test_vector_index_exists(db):
    definition = db.execute(text(
        "SELECT indexdef FROM pg_indexes WHERE indexname = 'ix_chunks_embedding_hnsw'")).scalar()
    assert "hnsw" in definition and "vector_cosine_ops" in definition


def test_database_cascades_document_to_chunks(documents, db):
    documents(("u", unit_vector(1)))
    db.execute(text("DELETE FROM documents"))
    db.commit()
    assert db.scalar(select(func.count()).select_from(Chunk)) == 0


def test_database_cascades_user_to_everything(db):
    user = User(username="u", password_hash="h")
    db.add(user)
    db.flush()
    db.add(Conversation(id="c", user_id=user.id, title="t"))
    db.flush()
    message = Message(conversation_id="c", role=Role.AI, content="m")
    db.add(message)
    db.flush()
    db.add(MessageSource(message_id=message.id, source="s"))
    db.commit()
    db.execute(text("DELETE FROM users"))
    db.commit()
    for model in (Conversation, Message, MessageSource):
        assert db.scalar(select(func.count()).select_from(model)) == 0


@pytest.mark.parametrize("vector, served_from_cache", [
    (unit_vector(1, 0.2), True),      # cosine similarity about 0.98
    (unit_vector(1, 1.0), False),     # about 0.71, below the 0.90 threshold
])
def test_semantic_cache(signed_in, corpus, llm, vector, served_from_cache):
    llm.vectors["original"] = unit_vector(1, 0)
    llm.vectors["paraphrase"] = vector
    c = signed_in()
    c.post("/chat", json={"query": "original"})
    r = c.post("/chat", json={"query": "paraphrase"})
    assert (r.json()["model_used"] == "cache") is served_from_cache


def test_status_endpoints(client, signed_in, corpus):
    assert client.get("/health").json()["status"] == "healthy"
    signed_in().post("/chat", json={"query": "What is a bond?"})
    stats = client.get("/cache").json()
    assert stats["Exact Match Cache"]["misses"] == 1
    assert stats["Semantic Cache"]["cached_entries"] == 1


def test_tracing_is_off_during_tests():
    from langsmith.utils import tracing_is_enabled
    assert not tracing_is_enabled()

def test_cache_entries_honour_the_configured_ttl(signed_in, corpus, redis):
    signed_in().post("/chat", json={"query": "What is a bond?"})
    ttls = [redis.ttl(k) for k in redis.scan_iter("cache:*")]
    assert ttls and all(t <= 300 for t in ttls)
