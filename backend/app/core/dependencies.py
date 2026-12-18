from app.modules.chatbot.chatbot import ChatBotAgent
from app.modules.chatbot.conversation_history_manager import ConversationHistoryManager
from app.modules.chatbot.monitoring import get_logger

logger = get_logger()
chatbot = ChatBotAgent()
conversation_history_manager = ConversationHistoryManager()