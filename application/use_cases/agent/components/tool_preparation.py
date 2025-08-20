from __future__ import annotations

from typing import Any, Dict, Tuple

from application.agent.tools.company_tools import (
    build_company_profile_tool,
    build_update_company_tool,
)
from application.agent.tools.credit_tools import (
    build_credit_analysis_tool,
    build_credit_scenario_tool,
)


def prepare_tools(
    logger,
    llm: Any,
    company_profile_uc,
    update_company_uc=None,
    risk_scoring_service=None,
) -> Tuple[Any, Dict[str, Any]]:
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
    if update_company_uc is not None:
        try:
            tools.append(build_update_company_tool(update_company_uc))
        except Exception:  # pragma: no cover
            logger.exception(
                "[prepare_tools] build_update_company_tool failed", exc_info=True
            )
    # Credit/risk tools are agent-only; register if service provided
    if risk_scoring_service is not None:
        try:
            tools.append(build_credit_analysis_tool(risk_scoring_service))
            tools.append(build_credit_scenario_tool())
        except Exception:  # pragma: no cover
            logger.exception(
                "[prepare_tools] credit tools registration failed", exc_info=True
            )
    tool_map = {t.name: t for t in tools}
    if tools:
        logger.debug("[prepare_tools] binding_tools count=%s", len(tools))
        llm = llm.bind_tools(tools, tool_choice="auto")
    return llm, tool_map


__all__ = ["prepare_tools"]
