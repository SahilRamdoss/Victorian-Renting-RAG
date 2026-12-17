from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, Request, Response, HTTPException
from fastapi.responses import JSONResponse
from app.core.db import engine
from app.models import Base, Role
from app import models
from typing import Annotated
from sqlalchemy.orm import Session
from app.core.db import get_db
from sqlalchemy import text
from app.modules.chatbot.chatbot import ChatBotAgent
from slowapi import Limiter
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from app.schema import ChatbotResponse, UserQuery, HealthResponse, ConversationHistoryResponse, ConversationHistoryRequest, ErrorResponse, PastMessage, PastConversationRequest, DeleteConversationRequest
from app.core.config import get_settings
import os
from app.modules.chatbot.monitoring import get_logger
from uuid import uuid4
from app.modules.chatbot.conversation_history_manager import ConversationHistoryManager

@asynccontextmanager
async def lifespan(app:FastAPI):
    
    settings = get_settings()

    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(bind=engine)

    logger.info("Starting backend API...", extra={"extra_data": {
        "primary_model": settings.primary_model,
        "fallback_model": settings.fallback_model,
        "tracing_enabled": settings.langchain_tracing
    }})

    logger.info("All components initialized. Ready to serve requests.")
    
    yield

    logger.info("Shutting down...")


app = FastAPI(
    title="Victorian RAG Chatbot",
    description="The answer to all your questions concerning rentals in Victoria.",
    version="1.0.0",
    lifespan=lifespan
    )

# Initializing components
chatbot = ChatBotAgent()
conversationHistoryManager = ConversationHistoryManager()
logger = get_logger()
limiter = Limiter(key_func=get_remote_address, headers_enabled=True)
app.state.limiter = limiter

os.environ["LANGSMITH_TRACING"] = "true"
os.environ["LANGSMITH_PROJECT"] = "victorian-rental-rag-chatbot"

@app.post("/chat", response_model=ChatbotResponse | ErrorResponse)
@limiter.limit(get_settings().rate_limit)
def query_chatbot(request: Request,  response: Response, user_query: UserQuery, db: Annotated[Session, Depends(get_db)]):
    # Obtain the conversatiion id
    conversation_id: str = str(user_query.conversation_id or uuid4())
    user_id: int = 1
    query: str = user_query.query
    try: 
        # Add user message to conversation history
        conversationHistoryManager.save_to_history(db=db, message_content=query, user_id=user_id, conversation_id=conversation_id, role=Role.HUMAN)
        # Generate Chatbot response 
        chatBotResponse: ChatbotResponse = chatbot.invoke(db=db, query=query, thread_id=conversation_id)
        # Extract chatbot message and sources
        model_message:str = chatBotResponse.response
        message_source : set[str] = chatBotResponse.sources
        # Add chatbot message to the conversation history
        conversationHistoryManager.save_to_history(db=db, message_content=model_message, user_id=user_id, conversation_id=conversation_id, role=Role.AI, sources=message_source)

        return chatBotResponse
      
    except Exception as e:
        logger.exception(e)

        return ErrorResponse(
            error_response="I'm sorry. I'm having trouble processing your request right now. Please try again in a moment.",
            extra_data= {
                "conversation_id":conversation_id
            }
        )

@app.post("/conversation_history", response_model=ConversationHistoryResponse)
@limiter.limit(get_settings().rate_limit)
async def conversation_history(request: Request, response: Response, payload: ConversationHistoryRequest, db: Annotated[Session, Depends(get_db)]):
    try:
        return conversationHistoryManager.get_conversation_history(db=db, user_id=payload.user_id)
    except Exception as e:
        logger.exception(e)
        raise HTTPException(status_code=500, detail="Could not fetch conversation history")

@app.post("/deleteChat", status_code=204)
@limiter.limit(get_settings().rate_limit)
async def delete_conversation(request: Request, response: Response, body: DeleteConversationRequest, db: Annotated[Session, Depends(get_db)]):
    try:
        # Delete the conversation
        conversationHistoryManager.delete_conversation(db=db, conversation_id=body.conversation_id, user_id=body.user_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Conversation not found")
    except Exception as e:
        logger.exception(e)
        raise HTTPException(status_code=500, detail="Could not delete the chat. Please try again.")


@app.post("/pastConversation", response_model=list[PastMessage] | ErrorResponse)
@limiter.limit(get_settings().rate_limit)
def getPastConversation(request: Request, response: Response, body: PastConversationRequest, db: Annotated[Session, Depends(get_db)]):
    try:
        return conversationHistoryManager.get_past_conversation(conversation_id=body.conversation_id, db=db, user_id=body.user_id)
    except Exception as e:
        logger.exception(e)
        return ErrorResponse(
            error_response="I'm sorry. I'm having trouble fetching your chat right now. Please try again in a moment.",
            extra_data=dict()
        )



@app.get("/health", response_model=HealthResponse)
async def health():
    checks = {
        "chabot": chatbot is not None,
    }

    all_healthy = all(checks.values())

    return HealthResponse(
        status="healthy" if all_healthy else "degraded",
        checks=checks
    )

@app.get("/cache")
async def cache_stats():
    try:
        return chatbot.get_cache_stats()
    except Exception as e:
        logger.exception(e)

async def rate_limit_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    logger.warning(
        "Rate limit exceeded",
        extra={"extra_data": {
            "client": get_remote_address(request),
            "path": request.url.path,
            "limit": str(exc.detail),
        }},
    )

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

    # Adds Retry-After and X-RateLimit-* headers (needs headers_enabled=True)
    view_limit = getattr(request.state, "view_rate_limit", None)
    if view_limit is not None:
        response = request.app.state.limiter._inject_headers(response, view_limit)

    return response

# Add the exception handler
app.add_exception_handler(RateLimitExceeded, rate_limit_handler)  # type: ignore[arg-type]