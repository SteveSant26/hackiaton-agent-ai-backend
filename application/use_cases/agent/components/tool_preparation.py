from __future__ import annotations

from typing import Any, Dict, Tuple

try:  # Optional import only for type checking / docs
    from langchain_openai import ChatOpenAI  # type: ignore
except Exception:  # pragma: no cover
    ChatOpenAI = Any  # type: ignore

from application.agent.tools import build_company_profile_tool


def prepare_tools(logger, llm: Any, company_profile_uc) -> Tuple[Any, Dict[str, Any]]:
    """Registra herramientas y retorna (llm_bind, tool_map).

    Nota: llm.bind_tools devuelve un Runnable, no necesariamente ChatOpenAI; se
    tipa como Any para evitar conflictos de análisis estático (Pylance).
    """
    tools = []
    if company_profile_uc is not None:
        try:
            tools.append(build_company_profile_tool(company_profile_uc))
        except Exception:  # pragma: no cover
            logger.exception(
                "[prepare_tools] build_company_profile_tool failed", exc_info=True
            )
    tool_map = {t.name: t for t in tools}
    if tools:
        logger.debug("[prepare_tools] binding_tools count=%s", len(tools))
        llm = llm.bind_tools(tools, tool_choice="auto")
    return llm, tool_map


__all__ = ["prepare_tools"]
