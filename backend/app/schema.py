from pydantic import BaseModel, Field
from typing import Optional
from uuid import UUID
from app.models import Role
from datetime import datetime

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
    user_id: int

class ConversationHistoryResponse(BaseModel):
    user_id: int
    conversation_ids: Optional[list[str]]
    titles: Optional[list[str]]

class ConversationMessage(BaseModel):
    role: Role
    message_content: str


class HealthResponse(BaseModel):
    """Health check Response"""
    status: str = "healthy"
    version: str = "1.0.0"
    checks: dict = {}

class PastMessage(BaseModel):
    """Past conversation response schema"""
    id: int
    role: Role
    content: str
    created_at: datetime
    sources: list[str | None]

class PastConversationRequest(BaseModel):
    conversation_id: str

class DeleteConversationRequest(BaseModel):
    conversation_id: str

class AuthRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str

class ErrorResponse(BaseModel):
    """Schema for error responses"""
    error_response: str
    extra_data: dict