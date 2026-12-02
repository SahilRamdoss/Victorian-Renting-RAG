from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends
from app.core.db import engine
from app.models import Base
from app import models
from app.schema import UserQuery
from typing import Annotated
from sqlalchemy.orm import Session
from app.core.db import get_db
from sqlalchemy import text
from app.core.config import get_settings
from app.modules.chatbot import ChatBot
import os


@asynccontextmanager
async def lifespan(app:FastAPI):
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(bind=engine)
    yield

app = FastAPI(lifespan=lifespan)

chatbot = ChatBot(llm_model="openai:gpt-5.4-nano", embedder=get_settings().embedding_model, temperature=0)

os.environ["LANGSMITH_TRACING"] = "true"
os.environ["LANGSMITH_PROJECT"] = "victorian-rental-rag-chatbot"

@app.post("/chat")
def query_chatbot(user_query: UserQuery, db: Annotated[Session, Depends(get_db)]):
    return chatbot.ask(db=db, user_query=user_query)