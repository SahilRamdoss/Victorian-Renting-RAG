from pydantic import BaseModel, Field
from typing import Optional
from uuid import UUID

class UserQuery(BaseModel):
    query: str = Field(
        ...,
        min_length=1,
        max_length=10000,
        description="The user's message to the chatbot"
    )
    conversation_id: Optional[UUID] = Field(
        default=None,
        description="Conversation thread ID"
    )

class ChatbotResponse(BaseModel):
    response: str
    sources: set[str]
    model_used: Optional[str]
    error: Optional[str]
    warnings: Optional[list[str]]
    conversation_id: Optional[str]

class ConversationHistoryRequest(BaseModel):
    user_id: str

class ConversationHistoryResponse(BaseModel):
    user_id: str
    conversation_ids: Optional[list[str]]
    titles: Optional[list[str]]


class HealthResponse(BaseModel):
    """Health check Response"""
    status: str = "healthy"
    version: str = "1.0.0"
    checks: dict = {}