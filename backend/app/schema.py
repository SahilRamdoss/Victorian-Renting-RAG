from pydantic import BaseModel, Field
from typing import Optional

class UserQuery(BaseModel):
    query: str = Field(
        ...,
        min_length=1,
        max_length=10000,
        description="The user's message to the chatbot"
    )
    thread_id: str = Field(
        default="default",
        description="Conversation thread ID"
    )

class ChatbotResponse(BaseModel):
    response: str
    sources: set[str]
    model_used: Optional[str]
    error: Optional[str]
    warnings: Optional[list[str]]

class HealthResponse(BaseModel):
    """Health check Response"""
    status: str = "healthy"
    environment: str
    version: str = "1.0.0"
    checks: dict = {}

class MetricsResponse(BaseModel):
    """Metrics endpoint Response"""
    total_requests: int
    total_errors: int
    error_rate: str
    avg_latency_ms: float
    cache_hit_rate: str
    total_input_tokens: int
    total_output_tokens: int

class ErrorResponse(BaseModel):
    """Standard error response"""
    error: str
    detail: str | None = None
    request_id: str | None = None