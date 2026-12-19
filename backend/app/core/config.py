from pydantic_settings import BaseSettings
from functools import lru_cache

class Settings(BaseSettings):
    # Database Configurations
    database_url: str = ""

    # Agent configurations
    openai_api_key: str
    primary_model: str = "gpt-5.4-nano"
    fallback_model: str = "gpt-5-mini"
    embedding_model: str = "text-embedding-3-small"
    evaluator_model: str = "gpt-4o-mini"
    rewriter_model: str = "gpt-4o-mini"
    embedding_dim: int = 1536
    max_retries: int = 3
    max_doc_retries: int = 2
    max_primary_model_retries: int = 2
    max_history_messages: int = 5
    max_tokens_per_request: int = 5000
    max_history_tokens: int = max_history_messages * max_tokens_per_request

    # Langsmith
    langchain_tracing: bool = True
    langchain_api_key: str = ""
    langchain_project: str = "victorian-rental-rag-chatbot"

    # Application
    log_level: str = "INFO"
    rate_limit: str = "20/minute"
    cache_ttl_seconds: int = 300

    # Redis configurations
    redis_url: str
    session_ttl_seconds: int = 60 * 60 * 24 * 7
    cookie_secure: bool = False

    model_config = {
        "env_file": ".env",
        "extra": "ignore"
    }

@lru_cache
def get_settings() -> Settings:
    return Settings()