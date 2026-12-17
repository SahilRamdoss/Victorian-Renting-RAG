from sqlalchemy.orm import Session
from app.models import Role
from app.models import Conversation, Message, MessageSource
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from app.core.config import get_settings
from pydantic import SecretStr
from app.schema import ConversationHistoryResponse, PastMessage
from sqlalchemy import select, func

class ConversationHistoryManager:

    def __init__(self):
        llm = ChatOpenAI(
            model="gpt-4o-mini",
            api_key= SecretStr(get_settings().openai_api_key),
            temperature=0.3,
            max_retries=0
        )

        prompt = ChatPromptTemplate.from_messages([
            ("system", """
                Given a user's input, summarize what he is discussing. Your summary MUST:

                 1) represent the topic of the user's input.
                 2) not exceed 5 words.

                 OUTPUT ONLY THE SUMMARY, NOTHING ELSE!
            """),
            ("human", """
                User query: {query}
            """)
        ])

        self.__rag_chain = prompt | llm | StrOutputParser()

    def save_to_history(self, db: Session, message_content: str, user_id: int, conversation_id: str, role: Role, sources: set[str] | None = None) -> None:
        try:
            conversation  = db.get(Conversation, conversation_id)

            if conversation is None:
                # Create a summary for the conversation
                summary = self.__rag_chain.invoke({"query": message_content})
                # Create a conversation history object
                conversation = Conversation(id=conversation_id, user_id=user_id, title=summary)
                db.add(conversation)
                db.flush()
            elif conversation.user_id != user_id:
                raise PermissionError("Conversation does not belong to this user!")
            else:
                # Move the conversation to the top of the history
                conversation.updated_at = func.now()

            message = Message(
                conversation_id=conversation_id,
                role=role,
                content=message_content
            )

            db.add(message)
            db.flush() 

            db.add_all(
                MessageSource(message_id=message.id, source=source)
                for source in sources or ()
            )

            db.commit()
            db.refresh(message)

        except Exception:
            db.rollback()
            raise


    def get_conversation_history(self, db: Session, user_id: int) -> ConversationHistoryResponse | None:
        stmt = (
            select(Conversation.id, Conversation.title)
            .where(Conversation.user_id == user_id)
            .order_by(Conversation.updated_at.desc())
        )

        rows = db.execute(stmt).all()

        conversation_ids = [row.id for row in rows]
        titles = [row.title for row in rows]

        return ConversationHistoryResponse(
            user_id=user_id,
            conversation_ids=conversation_ids,
            titles=titles
        )

    def get_past_conversation(self, db: Session, conversation_id: str, user_id: int) -> list[PastMessage]:
        stmt = (
            select(Message, MessageSource.source)
            .join(Conversation, Conversation.id == Message.conversation_id)
            .outerjoin(MessageSource, MessageSource.message_id == Message.id)
            .where(
                Message.conversation_id == conversation_id,
                Conversation.user_id == user_id,
            )
            .order_by(Message.created_at.asc(), Message.id.asc(), MessageSource.id.asc())
        )

        rows = db.execute(stmt).all()

        messages: dict[int, PastMessage] = {}

        for message, source in rows:
            entry = messages.get(message.id)
            if entry is None:
                entry = messages[message.id] = PastMessage(
                    id=message.id,
                    role=message.role,
                    content=message.content,
                    created_at=message.created_at,
                    sources=[],
                )
            if source is not None:
                entry.sources.append(source)

        result: list[PastMessage] = list(messages.values())

        return result

    def delete_conversation(self, db: Session, conversation_id: str, user_id: int) -> None:
        try:
            conversation = db.get(Conversation, conversation_id)

            if conversation is None or conversation.user_id != user_id:
                raise ValueError("Conversation not found!")

            db.delete(conversation)
            db.commit()

        except Exception:
            db.rollback()
            raise