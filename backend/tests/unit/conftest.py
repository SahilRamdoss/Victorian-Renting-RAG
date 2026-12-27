"""Shared setup for the unit tests. Nothing here talks to OpenAI, Redis or Postgres."""
import os

# Tracing is forced OFF so test runs are never sent to LangSmith.
os.environ["LANGSMITH_TRACING"] = "false"
os.environ["LANGCHAIN_TRACING_V2"] = "false"

# Placeholders so importing app.core.* works in CI. Variables already set in the
# environment win; these take priority over a .env file.
# openai_api_key and redis_url are required by Settings. db.py creates its engine
# at import, and SQLite needs no Postgres driver (no test connects to it).
os.environ.setdefault("OPENAI_API_KEY", "sk-test-not-a-real-key")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
