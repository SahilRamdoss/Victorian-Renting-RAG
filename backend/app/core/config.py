from pydantic_settings import BaseSettings
from functools import lru_cache

class Settings(BaseSettings):
    # Database Configurations
    database_url: str = ""
    embedding_dim: int = 1536

    # LLM configurations
    openai_api_key: str
    primary_model: str = "openai:gpt-5.4-nano"
    fallback_model: str = "openai:gpt-5-mini"

    # Langsmith
    langchain_tracing: bool = True
    langchain_api_key: str = ""
    langchain_project: str = "victorian-rental-rag-chatbot"

    # Application
    log_level: str = "INFO"
    rate_limit: str = "20/minute"
    cache_ttl_seconds: int = 300
    max_retries: int = 3

    model_config = {
        "env_file": ".env",
        "extra": "ignore"
    }

@lru_cache
def get_settings() -> Settings:
    return Settings()