from fastapi import APIRouter
from app.core.dependencies import chatbot, logger
from app.schema import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health():
    checks = {"chatbot": chatbot is not None}
    return HealthResponse(
        status="healthy" if all(checks.values()) else "degraded",
        checks=checks,
    )


@router.get("/cache")
async def cache_stats():
    try:
        return chatbot.get_cache_stats()
    except Exception as e:
        logger.exception(e)