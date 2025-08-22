from __future__ import annotations

from dataclasses import dataclass
from typing import Any, List
from pydantic import SecretStr

from domain.interfaces.llm import IChatLLM, IChatLLMFactory
from .runnable_wrapper import RunnableChatWrapper
from infrastructure.core.settings_config import settings
from langchain_openai import ChatOpenAI
from infrastructure.logging import get_logger

logger = get_logger("llm.openai")


class OpenAIChatLLM(IChatLLM):
    def __init__(
        self,
        *,
        model: str,
        temperature: float | None,
        api_key: str | SecretStr | None,
        streaming: bool = True,
    ):
        api_key_value = (
            api_key.get_secret_value() if isinstance(api_key, SecretStr) else api_key
        )
        if api_key_value is None:
            raise ValueError("API key must not be None")
        # Limitar tokens de salida si está configurado para mejorar latencia
        max_toks = settings.agent_settings.response_max_tokens
        max_toks = int(max_toks) if max_toks is not None else None

        if isinstance(max_toks, int) and max_toks <= 0:
            logger.warning(
                "[OpenAIChatLLM] response_max_tokens=%s inválido; se omite para usar default del proveedor",
                max_toks,
            )
            max_toks = None
        kwargs = {
            "model": model,
            "temperature": temperature if temperature is not None else 0.0,
            "api_key": SecretStr(str(api_key_value)),
            "streaming": streaming,
        }
        if isinstance(max_toks, int) and max_toks >= 16:
            kwargs["max_tokens"] = int(max_toks)
        else:
            if max_toks is not None:
                logger.info("[OpenAIChatLLM] max_tokens omitido por ser muy bajo (<16)")
        model_kwargs: dict[str, Any] = {}
        stream_opts = {
            "include_usage": bool(settings.agent_settings.stream_include_usage)
        }
        if stream_opts:
            model_kwargs["stream_options"] = stream_opts
        use_responses_api = settings.agent_settings.use_responses_api
        if use_responses_api is not None:
            model_kwargs["use_responses_api"] = bool(use_responses_api)
        logprobs = settings.agent_settings.logprobs
        if logprobs is not None:
            model_kwargs["logprobs"] = bool(logprobs)
        if model_kwargs:
            kwargs["model_kwargs"] = model_kwargs

        logger.debug(
            "[OpenAIChatLLM] init model=%s temp=%s streaming=%s max_tokens=%s",
            model,
            temperature,
            streaming,
            kwargs.get("max_tokens"),
        )
        self._inner = ChatOpenAI(**kwargs)

    @property
    def model_name(self) -> str:  # pragma: no cover - acceso trivial
        return getattr(self._inner, "model_name", "unknown")

    def invoke(self, messages: List[Any]):  # type: ignore[override]
        logger.debug("[OpenAIChatLLM] invoke called with messages=%s", messages)
        return self._inner.invoke(messages)  # type: ignore[arg-type]

    def stream(self, messages: List[Any]):  # type: ignore[override]
        logger.debug("[OpenAIChatLLM] stream called with messages=%s", messages)
        return self._inner.stream(messages)  # type: ignore[arg-type]

    def bind_tools(self, tools: list[Any], tool_choice: str = "auto") -> IChatLLM:  # type: ignore[override]
        bound = self._inner.bind_tools(tools, tool_choice=tool_choice)
        return RunnableChatWrapper(bound, base_model=self)

    def as_langchain(self) -> Any:  # type: ignore[override]
        return self._inner


@dataclass
class OpenAIChatLLMFactory(IChatLLMFactory):
    def create(self, *, model: str, temperature: float | None = None) -> IChatLLM:  # type: ignore[override]
        api_key = settings.agent_settings.agent_ai_api_key  # SecretStr
        return OpenAIChatLLM(model=model, temperature=temperature, api_key=api_key)


__all__ = ["OpenAIChatLLM", "OpenAIChatLLMFactory"]
