from sqlalchemy.orm import Session
from app.models import Role
from app.models import UserConversationHistory, UserConversationHistoryMessages
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from app.core.config import get_settings
from pydantic import SecretStr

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

    def save_to_history(self, db: Session, message_content: str, user_id: str, conversation_id: str, role: Role):
        try:
            conversation  = db.get(UserConversationHistory, conversation_id)

            if conversation is None:
                # Create a summary for the conversation
                summary = self.__rag_chain.invoke({"query": message_content})
                # Create a conversation history object
                conversation = UserConversationHistory(id=conversation_id, user_id=user_id, summary=summary)
                db.add(conversation)
                db.flush()
            elif conversation.user_id != user_id:
                raise PermissionError("Conversation does not belong to this user!")

            message = UserConversationHistoryMessages(
                conversation_id=conversation_id,
                role=role,
                message=message_content
            )

            db.add(message)
            db.commit()
            db.refresh(message)

        except Exception:
            db.rollback()
            raise
