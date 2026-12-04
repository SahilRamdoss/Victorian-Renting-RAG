from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends
from app.core.db import engine
from app.models import Base
from app import models
from typing import Annotated
from sqlalchemy.orm import Session
from app.core.db import get_db
from sqlalchemy import text
from app.core.config import get_settings
from app.modules.chatbot import ChatBotAgent
from app.schema import ChatbotResponse, UserQuery, HealthResponse, MetricsResponse, ErrorResponse
import os


@asynccontextmanager
async def lifespan(app:FastAPI):
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(bind=engine)
    yield

app = FastAPI(lifespan=lifespan)

chatbot = ChatBotAgent()

os.environ["LANGSMITH_TRACING"] = "true"
os.environ["LANGSMITH_PROJECT"] = "victorian-rental-rag-chatbot"

@app.post("/chat")
def query_chatbot(user_query: UserQuery, db: Annotated[Session, Depends(get_db)]):
    try: 
        return chatbot.invoke(db=db, query=user_query.query)
    except Exception as e:
        return ChatbotResponse(
            response= "I'm sorry. I'm having trouble processing your request right now. Please try again in a moment.",
            sources= set(""),
            model_used= "",
            error=str(e),
            warnings=None
        )