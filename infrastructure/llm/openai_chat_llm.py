from __future__ import annotations

"""Implementación concreta de IChatLLM usando langchain_openai.ChatOpenAI.

Objetivo: encapsular detalles de proveedor y exponer una API estable hacia la
capa de aplicación.
"""

from dataclasses import dataclass
from typing import Any, Iterable, List
from pydantic import SecretStr

from domain.interfaces.llm import IChatLLM, IChatLLMFactory
from infrastructure.core.settings_config import settings

try:  # dependencias opcionales
    from langchain_openai import ChatOpenAI  # type: ignore
except Exception:  # pragma: no cover
    ChatOpenAI = None  # type: ignore


class OpenAIChatLLM(IChatLLM):
    def __init__(self, *, model: str, temperature: float | None, api_key: str | SecretStr | None):
        if ChatOpenAI is None:
            raise RuntimeError("langchain_openai no disponible")
        api_key_value = api_key.get_secret_value() if isinstance(api_key, SecretStr) else api_key
        self._inner = ChatOpenAI(
            model=model,
            temperature=temperature if temperature is not None else 0.0,
            api_key=api_key_value,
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
        wrapper = _RunnableChatWrapper(bound, base_model=self)
        return wrapper

    def as_langchain(self) -> Any:  # type: ignore[override]
        return self._inner


class _RunnableChatWrapper(OpenAIChatLLM):
    """Wrapper para objetos devueltos por bind_tools (runnable) manteniendo contrato IChatLLM."""

    def __init__(self, runnable: Any, base_model: OpenAIChatLLM):
        # No recreamos ChatOpenAI; reutilizamos configuración del base.
        self._inner = runnable
        self._base = base_model

    @property
    def model_name(self) -> str:  # pragma: no cover
        return self._base.model_name

    def bind_tools(self, tools: list[Any], tool_choice: str = "auto") -> IChatLLM:  # type: ignore[override]
        # Permitir chaining
        bound = self._inner.bind_tools(tools, tool_choice=tool_choice)
        return _RunnableChatWrapper(bound, base_model=self._base)


@dataclass
class OpenAIChatLLMFactory(IChatLLMFactory):
    def create(self, *, model: str, temperature: float | None = None) -> IChatLLM:  # type: ignore[override]
        api_key = settings.agent_settings.openai_api_key  # SecretStr
        return OpenAIChatLLM(model=model, temperature=temperature, api_key=api_key)


__all__ = ["OpenAIChatLLM", "OpenAIChatLLMFactory"]
