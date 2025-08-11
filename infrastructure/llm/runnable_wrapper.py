from __future__ import annotations

"""Wrapper genérico para resultados de bind_tools que preserva el contrato IChatLLM.

Evita duplicación entre implementaciones concretas (OpenAI, Groq, etc.).
El wrapper delega toda la funcionalidad al runnable resultante y mantiene una
referencia al modelo base original para exponer metadatos (model_name) y
permitir encadenar más herramientas sin perder el contexto del modelo inicial.
"""
from typing import Any, Iterable
from domain.interfaces.llm import IChatLLM


class RunnableChatWrapper(IChatLLM):
    def __init__(self, runnable: Any, base_model: IChatLLM):
        self._inner = runnable  # runnable con herramientas ya binded
        self._base = base_model  # modelo original (para metadata)

    # --- IChatLLM API --- #
    def invoke(self, messages: list[Any]):  # type: ignore[override]
        return self._inner.invoke(messages)  # type: ignore[arg-type]

    def stream(self, messages: list[Any]):  # type: ignore[override]
        # Algunos runnables pueden no soportar stream; se intenta fallback
        if hasattr(self._inner, "stream"):
            return self._inner.stream(messages)  # type: ignore[arg-type]
        # Fallback a invocación simple envuelta en iterable
        yield self._inner.invoke(messages)  # pragma: no cover (ruta poco usada)

    def bind_tools(self, tools: list[Any], tool_choice: str = "auto") -> IChatLLM:  # type: ignore[override]
        bound = self._inner.bind_tools(tools, tool_choice=tool_choice)
        return RunnableChatWrapper(bound, base_model=self._base)

    def as_langchain(self) -> Any:  # type: ignore[override]
        return self._inner

    @property  # type: ignore[override]
    def model_name(self) -> str:  # pragma: no cover - simple delegación
        return getattr(self._base, "model_name", "unknown")


__all__ = ["RunnableChatWrapper"]
