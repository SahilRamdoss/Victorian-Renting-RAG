from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.config import get_settings
from app.core.limiter import limiter
from app.core.dependencies import conversation_history_manager, chatbot
from app.core.monitoring import get_logger
from app.core.sessions import get_current_user
from app.schema import (
    ConversationHistoryResponse, DeleteConversationRequest,
    ErrorResponse, PastConversationRequest, PastMessage,
)

router = APIRouter(tags=["conversations"])

logger = get_logger()


@router.post("/conversation_history", response_model=ConversationHistoryResponse)
@limiter.limit(get_settings().rate_limit)
async def conversation_history(
    request: Request, response: Response,
    user: Annotated[dict, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    try:
        return conversation_history_manager.get_conversation_history(db=db, user_id=user["user_id"])
    except Exception as e:
        logger.exception(e)
        raise HTTPException(status_code=500, detail="Could not fetch conversation history")


@router.post("/deleteChat", status_code=204)
@limiter.limit(get_settings().rate_limit)
async def delete_conversation(
    request: Request, response: Response,
    body: DeleteConversationRequest,
    user: Annotated[dict, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    try:
        conversation_history_manager.delete_conversation(
            db=db, conversation_id=body.conversation_id, user_id=user["user_id"]
        )
        chatbot.delete_conversation_memory(conversation_id=str(body.conversation_id))
    except ValueError:
        raise HTTPException(status_code=404, detail="Conversation not found")
    except Exception as e:
        logger.exception(e)
        raise HTTPException(status_code=500, detail="Could not delete the chat. Please try again.")


@router.post("/pastConversation", response_model=list[PastMessage] | ErrorResponse)
@limiter.limit(get_settings().rate_limit)
def get_past_conversation(
    request: Request, response: Response,
    body: PastConversationRequest,
    user: Annotated[dict, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    try:
        past_conversation: list[PastMessage] = conversation_history_manager.get_past_conversation(
            conversation_id=body.conversation_id, db=db, user_id=user["user_id"]
        )

        chatbot.load_past_conversation(conversation_id=body.conversation_id, past_messages=past_conversation)

        return past_conversation
    except Exception as e:
        logger.exception(e)
        return ErrorResponse(
            error_response="I'm sorry. I'm having trouble fetching your chat right now. Please try again in a moment.",
            extra_data={},
        )