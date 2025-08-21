from __future__ import annotations

from typing import Any, Dict, Tuple
import logging

from application.agent.tools.company_tools import (
    build_company_profile_tool,
    build_update_company_tool,
)
from application.agent.tools.credit_tools import (
    build_credit_analysis_tool,
    build_credit_scenario_tool,
)
from application.agent.tools.social_tools import (
    build_scrape_social_tool,
)

from infrastructure.logging import log_execution, log_performance

@log_execution(include_args=False, include_result=True, log_level="INFO")
@log_performance(threshold_seconds=1.0)
def prepare_tools(
    logger,
    llm: Any,
    company_profile_uc,
    update_company_uc=None,
    risk_scoring_service=None,
    scrape_all_uc=None,
) -> Tuple[Any, Dict[str, Any]]:
    """Registra herramientas y retorna (llm_bind, tool_map).

    Nota: llm.bind_tools devuelve un Runnable, no necesariamente ChatOpenAI; se
    tipa como Any para evitar conflictos de análisis estático (Pylance).
    """
    log = logger or logging.getLogger("agent.prepare_tools")

    log.debug("[prepare_tools] Starting tool preparation")

    tools = []

    # Company profile tools
    if company_profile_uc is not None:
        try:
            tools.append(build_company_profile_tool(company_profile_uc))
        except Exception:
            log.error(
                "[prepare_tools] build_company_profile_tool failed", exc_info=True
            )

    if update_company_uc is not None:
        try:
            tools.append(build_update_company_tool(update_company_uc))
        except Exception:
            log.error("[prepare_tools] build_update_company_tool failed", exc_info=True)

    # Social scraping tool
    if scrape_all_uc is not None:
        try:
            log.debug("[prepare_tools] Building scrape_social_tool")
            scrape_tool = build_scrape_social_tool(scrape_all_uc, log)
            tools.append(scrape_tool)
            log.debug("[prepare_tools] scrape_social_tool added successfully")
        except Exception as e:  # pragma: no cover
            log.error(
                "[prepare_tools] build_scrape_social_tool failed: %s", e, exc_info=True
            )
    else:
        log.warning(
            "[prepare_tools] scrape_all_uc is None, scrape_social tool not registered"
        )

    # Credit/risk tools are agent-only; register if service provided
    if risk_scoring_service is not None:
        try:
            tools.append(build_credit_analysis_tool(risk_scoring_service))
            tools.append(build_credit_scenario_tool())
            log.debug("[prepare_tools] credit tools registered successfully")
        except Exception as e:  # pragma: no cover
            log.error(
                "[prepare_tools] credit tools registration failed: %s", e, exc_info=True
            )

    tool_map = {t.name: t for t in tools}

    tools_list = list(tool_map.keys())
    log.debug("[prepare_tools] Registered tools: %s", tools_list)

    if tools:
        log.debug("[prepare_tools] binding_tools count=%s", len(tools))
        llm.bind_tools(tools, tool_choice="auto")   # <-- ya no reasigno
    else:
        log.warning("[prepare_tools] No tools to bind!")
    log.info("[prepare_tools] Tool preparation complete")
    return llm, tool_map


__all__ = ["prepare_tools"]
