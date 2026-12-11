from sqlalchemy.orm import Session
from backend.app.models import Role
from backend.app.models import UserConversationHistory, UserConversationHistoryMessages

class ConversationHistoryManager:

    def __init__(self):
        pass

    def save_to_history(self, db: Session, message_content: str, user_id: str, conversation_id: str, role: Role):
        try:
            conversation  = db.get(UserConversationHistory, conversation_id)

            if conversation is None:
                conversation = UserConversationHistory(id=conversation_id, user_id=user_id)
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
