"""
Integration tests: real FastAPI app, Postgres and Redis; fake OpenAI.

THESE TESTS DELETE DATA. To protect your own:
  * connection settings come only from TEST_DATABASE_URL / TEST_REDIS_URL, never
    from DATABASE_URL / REDIS_URL or .env;
  * the database name must end in "_test";
  * a database or Redis that already holds data, and was not marked by an earlier
    test run, is refused;
  * OpenAI and LangSmith are never contacted.
"""
import os
import sys

import pytest
import redis as redis_lib
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

MARKER = "pytest_integration_marker"

DB_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://test:test@127.0.0.1:55432/rag_integration_test")
REDIS_URL = os.environ.get("TEST_REDIS_URL", "redis://127.0.0.1:56379/0")


def refuse(reason):
    pytest.exit(f"Integration tests stopped, nothing was deleted: {reason}", returncode=4)


if any(m == "app" or m.startswith("app.") for m in sys.modules):
    refuse("app was already imported. Run tests/integration in its own pytest command.")

if not (make_url(DB_URL).database or "").endswith("_test"):
    refuse(f"database name {make_url(DB_URL).database!r} does not end in '_test'.")


def check_database():
    engine = create_engine(DB_URL)
    try:
        with engine.begin() as conn:
            tables = inspect(conn).get_table_names()
            if MARKER not in tables:
                for table in tables:
                    if conn.execute(text(f'SELECT EXISTS (SELECT 1 FROM "{table}")')).scalar():
                        refuse(f"table {table!r} already contains data.")
                conn.execute(text(f"CREATE TABLE {MARKER} (id int)"))
    except Exception as e:
        if isinstance(e, pytest.exit.Exception):
            raise
        refuse(f"cannot reach the test database ({type(e).__name__}). Is it running?")
    finally:
        engine.dispose()


def check_redis():
    client = redis_lib.Redis.from_url(REDIS_URL, decode_responses=True)
    try:
        if client.dbsize() and not client.exists(MARKER):
            refuse("the test Redis already contains keys.")
        client.set(MARKER, "1")
    except redis_lib.RedisError as e:
        refuse(f"cannot reach the test Redis ({type(e).__name__}). Is it running?")


check_redis()
check_database()

# Assigned (not setdefault) so that nothing from your shell or .env is used.
os.environ.update({
    "DATABASE_URL": DB_URL,
    "REDIS_URL": REDIS_URL,
    "OPENAI_API_KEY": "sk-test-not-a-real-key",
    "PRIMARY_MODEL": "primary", "FALLBACK_MODEL": "fallback",
    "EMBEDDING_DIM": "1536", "MAX_RETRIES": "3", "MAX_DOC_RETRIES": "2",
    "MAX_PRIMARY_MODEL_RETRIES": "2", "MAX_HISTORY_MESSAGES": "5",
    "MAX_TOKENS_PER_REQUEST": "5000", "MAX_HISTORY_TOKENS": "25000",
    "RATE_LIMIT": "20/minute", "SESSION_TTL_SECONDS": "3600",
    "CACHE_TTL_SECONDS": "300", "COOKIE_SECURE": "false",
    "LANGSMITH_API_KEY": "", "LANGCHAIN_API_KEY": "",
})

# Replace OpenAI BEFORE the app is imported: app/core/dependencies.py builds the
# models at import time.
import langchain_openai  # noqa: E402

from .fakes import openai as fake_openai  # noqa: E402

langchain_openai.ChatOpenAI = fake_openai.chat_model
langchain_openai.OpenAIEmbeddings = lambda **_: fake_openai

from app.main import app  # noqa: E402

# app/main.py switches tracing on when imported; switch it off again.
os.environ["LANGSMITH_TRACING"] = "false"
os.environ["LANGCHAIN_TRACING_V2"] = "false"

from fastapi.testclient import TestClient  # noqa: E402

from app.core.db import Sessionlocal, engine  # noqa: E402
from app.core.dependencies import chatbot  # noqa: E402
from app.core.limiter import limiter  # noqa: E402
from app.core.redis_client import redis_client  # noqa: E402
from app.models import Base, Chunk, Document  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def schema():
    with TestClient(app):          # runs the app's startup: extension + create_all
        yield


@pytest.fixture(autouse=True)
def clean_state(schema):
    """Every test starts with empty tables, an empty Redis and fresh counters."""
    tables = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    # Delete keys one by one: FLUSHDB would also drop the search index.
    for key in redis_client.scan_iter():
        if key != MARKER:
            redis_client.delete(key)
    limiter.reset()
    fake_openai.reset()
    yield


@pytest.fixture
def llm():
    return fake_openai


@pytest.fixture
def agent():
    return chatbot


@pytest.fixture
def redis():
    return redis_client


@pytest.fixture
def db():
    with Sessionlocal() as session:
        yield session


@pytest.fixture
def client():
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def signed_in():
    """Factory: a client with its own account and session cookie."""
    def make(username="alice"):
        c = TestClient(app)
        r = c.post("/signup", json={"username": username, "password": "correct horse"})
        assert r.status_code == 201, r.text
        return c
    return make


@pytest.fixture
def documents(db):
    """Store one single-chunk document per (url, embedding) pair."""
    def add(*pairs):
        for url, vector in pairs:
            db.add(Document(url=url, title=url, lastmod="2026-01-01",
                            chunks=[Chunk(content=f"text of {url}", embedding=vector)]))
        db.commit()
    return add


@pytest.fixture
def corpus(documents, llm):
    documents(*[(f"https://x/{i}", llm.embed_query(f"doc {i}")) for i in range(3)])
