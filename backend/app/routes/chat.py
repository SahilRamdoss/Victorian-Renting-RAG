from typing import Annotated
from uuid import uuid4
from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.config import get_settings
from app.core.limiter import limiter
from app.core.dependencies import chatbot, conversation_history_manager
from app.core.monitoring import get_logger
from app.models import Role
from app.schema import ChatbotResponse, ErrorResponse, UserQuery

router = APIRouter(tags=["chat"])

logger = get_logger()

@router.post("/chat", response_model=ChatbotResponse | ErrorResponse)
@limiter.limit(get_settings().rate_limit)
def query_chatbot(
    request: Request,
    response: Response,
    user_query: UserQuery,
    db: Annotated[Session, Depends(get_db)],
):
    conversation_id = str(user_query.conversation_id or uuid4())
    user_id = 1
    query = user_query.query
    try:
        conversation_history_manager.save_to_history(
            db=db, message_content=query, user_id=user_id,
            conversation_id=conversation_id, role=Role.HUMAN,
        )
        result: ChatbotResponse = chatbot.invoke(db=db, query=query, thread_id=conversation_id)
        conversation_history_manager.save_to_history(
            db=db, message_content=result.response, user_id=user_id,
            conversation_id=conversation_id, role=Role.AI, sources=result.sources,
        )
        return result
    except Exception as e:
        logger.exception(e)
        return ErrorResponse(
            error_response="I'm sorry. I'm having trouble processing your request right now. Please try again in a moment.",
            extra_data={"conversation_id": conversation_id},
        )