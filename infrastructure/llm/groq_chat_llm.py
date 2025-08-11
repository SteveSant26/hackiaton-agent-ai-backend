from __future__ import annotations

"""Implementación concreta de IChatLLM usando langchain_openai.ChatOpenAI.

Objetivo: encapsular detalles de proveedor y exponer una API estable hacia la
capa de aplicación.
"""

from dataclasses import dataclass
from typing import Any, List
from pydantic import SecretStr

from domain.interfaces.llm import IChatLLM, IChatLLMFactory
from .runnable_wrapper import RunnableChatWrapper
from infrastructure.core.settings_config import settings

from langchain_groq import ChatGroq  # type: ignore


class GroqChatLLM(IChatLLM):
    def __init__(
        self,
        *,
        model: str,
        temperature: float | None,
        api_key: str | SecretStr | None,
        streaming: bool = True,
    ):
        if ChatGroq is None:
            raise RuntimeError("langchain_groq no disponible")
        api_key_value = (
            api_key.get_secret_value() if isinstance(api_key, SecretStr) else api_key
        )
        if api_key_value is None:
            raise ValueError("API key must not be None")
        self._inner = ChatGroq(
            model=model,
            temperature=temperature if temperature is not None else 0.0,
            api_key=SecretStr(str(api_key_value)),
            streaming=True,
        )

    @property
    def model_name(self) -> str:  # pragma: no cover - acceso trivial
        return getattr(self._inner, "model_name", "unknown")

    def invoke(self, messages: List[Any]):  # type: ignore[override]
        return self._inner.invoke(messages)  # type: ignore[arg-type]

    def stream(self, messages: List[Any]):  # type: ignore[override]
        return self._inner.stream(messages)  # type: ignore[arg-type]

    def bind_tools(self, tools: list[Any], tool_choice: str = "auto") -> IChatLLM:  # type: ignore[override]
        bound = self._inner.bind_tools(tools, tool_choice=tool_choice)
        return RunnableChatWrapper(bound, base_model=self)

    def as_langchain(self) -> Any:  # type: ignore[override]
        return self._inner


@dataclass
class GroqChatLLMFactory(IChatLLMFactory):
    def create(self, *, model: str, temperature: float | None = None) -> IChatLLM:  # type: ignore[override]
        api_key = settings.agent_settings.agent_ai_api_key  # SecretStr
        return GroqChatLLM(
            model=model, temperature=temperature, api_key=api_key, streaming=True
        )


__all__ = ["GroqChatLLM", "GroqChatLLMFactory"]
