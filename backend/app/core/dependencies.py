from app.modules.chatbot.chatbot import ChatBotAgent
from app.modules.chatbot.conversation_history_manager import ConversationHistoryManager
from app.modules.authentication.auth_manager import AuthManager

chatbot = ChatBotAgent()
conversation_history_manager = ConversationHistoryManager()
auth_manager = AuthManager()