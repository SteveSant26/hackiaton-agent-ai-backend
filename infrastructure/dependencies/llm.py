from infrastructure.llm.openai_chat_llm import OpenAIChatLLMFactory

from infrastructure.core.settings_config import settings

from infrastructure.llm import GroqChatLLMFactory

from domain.interfaces.llm import IChatLLMFactory

_factory: IChatLLMFactory | None = None


def get_llm_factory() -> IChatLLMFactory:
    global _factory
    if _factory is None:
        if settings.agent_settings.ai_provider == "openai":
            _factory = OpenAIChatLLMFactory()
        else:
            _factory = GroqChatLLMFactory()
    return _factory


__all__ = ["get_llm_factory"]
