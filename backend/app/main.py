import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address
from sqlalchemy import text

from app.core.config import get_settings
from app.core.db import engine
from app.core.monitoring import get_logger
from app.core.limiter import limiter
from app.models import Base
from app.routes import chat, conversations, health, auth

os.environ["LANGSMITH_TRACING"] = "true"
os.environ["LANGSMITH_PROJECT"] = "victorian-rental-rag-chatbot"

logger = get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(bind=engine)

    logger.info("Starting backend API...", extra={"extra_data": {
        "primary_model": settings.primary_model,
        "fallback_model": settings.fallback_model,
        "tracing_enabled": settings.langchain_tracing,
    }})
    logger.info("All components initialized. Ready to serve requests.")
    yield
    logger.info("Shutting down...")


app = FastAPI(
    title="Victorian RAG Chatbot",
    description="The answer to all your questions concerning rentals in Victoria.",
    version="1.0.0",
    lifespan=lifespan,
)
app.state.limiter = limiter


async def rate_limit_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    logger.warning("Rate limit exceeded", extra={"extra_data": {
        "client": get_remote_address(request),
        "path": request.url.path,
        "limit": str(exc.detail),
    }})
    response = JSONResponse(
        status_code=429,
        content={
            "response": "You're sending requests too quickly. Please wait a moment and try again.",
            "sources": [],
            "model_used": "",
            "error": f"Rate limit exceeded: {exc.detail}",
            "warnings": None,
        },
    )
    view_limit = getattr(request.state, "view_rate_limit", None)
    if view_limit is not None:
        response = request.app.state.limiter._inject_headers(response, view_limit)
    return response


app.add_exception_handler(RateLimitExceeded, rate_limit_handler)  # type: ignore[arg-type]

app.include_router(chat.router)
app.include_router(conversations.router)
app.include_router(health.router)
app.include_router(auth.router)