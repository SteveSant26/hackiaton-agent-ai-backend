from infrastructure.llm.openai_chat_llm import OpenAIChatLLMFactory
from domain.interfaces.llm import IChatLLMFactory

_factory: IChatLLMFactory | None = None

def get_llm_factory() -> IChatLLMFactory:
    global _factory
    if _factory is None:
        _factory = OpenAIChatLLMFactory()
    return _factory

__all__ = ["get_llm_factory"]
