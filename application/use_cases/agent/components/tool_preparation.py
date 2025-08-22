from __future__ import annotations

from typing import Any, Dict, Tuple, List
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

# ---- Cache opcional para evitar reconstruir tools en cada request ----
_TOOL_MAP_CACHE: Dict[str, Dict[str, Any]] = {}
_TOOLS_BOUND: bool = False  # deprecated behavior; keeping for backward compat logs


def _cache_key(
    *,
    has_company_uc: bool,
    has_update_uc: bool,
    has_risk_service: bool,
    has_scrape_uc: bool,
) -> str:
    """Genera una clave simple para el cache de tools según disponibilidad."""
    return f"company={has_company_uc}|update={has_update_uc}|risk={has_risk_service}|scrape={has_scrape_uc}"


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
    """
    Registra herramientas y retorna (llm, tool_map).

    Notas:
    - NO reasignamos `llm` con bind_tools: usamos `llm.bind_tools(...)` y devolvemos el `llm` original
      para preservar .stream() / .ainvoke().
    - Con cache opcional de tool_map y de “tools ya vinculadas” para reducir latencia.
    """
    log = logger or logging.getLogger("agent.prepare_tools")

    has_company_uc = company_profile_uc is not None
    has_update_uc = update_company_uc is not None
    has_risk_service = risk_scoring_service is not None
    has_scrape_uc = scrape_all_uc is not None

    ck = _cache_key(
        has_company_uc=has_company_uc,
        has_update_uc=has_update_uc,
        has_risk_service=has_risk_service,
        has_scrape_uc=has_scrape_uc,
    )

    log.debug(
        "[prepare_tools] Starting tool preparation | company=%s update=%s risk=%s scrape=%s cache_key=%s",
        has_company_uc,
        has_update_uc,
        has_risk_service,
        has_scrape_uc,
        ck,
    )

    # ---- Cache hit: reusar tool_map y evitar re-construir herramientas ----
    if ck in _TOOL_MAP_CACHE:
        tool_map = _TOOL_MAP_CACHE[ck]
        log.info(
            "[prepare_tools] Cache HIT (tool_map) | tools=%d keys=%s",
            len(tool_map),
            list(tool_map.keys()),
        )
        # Importante: bind_tools devuelve un wrapper; usarlo para invocaciones
        if tool_map:
            try:
                bound_llm = llm.bind_tools(list(tool_map.values()), tool_choice="auto")
                log.info(
                    "[prepare_tools] Tools bound to LLM (cached) | count=%d",
                    len(tool_map),
                )
                return bound_llm, tool_map
            except Exception:
                log.error(
                    "[prepare_tools] bind_tools failed on cached map", exc_info=True
                )
        log.info("[prepare_tools] No tools to bind (cached)")
        return llm, tool_map

    tools: List[Any] = []

    # Company profile tools
    if has_company_uc:
        try:
            tools.append(build_company_profile_tool(company_profile_uc))
            log.debug("[prepare_tools] build_company_profile_tool OK")
        except Exception:
            log.error(
                "[prepare_tools] build_company_profile_tool failed", exc_info=True
            )

    if has_update_uc:
        try:
            tools.append(build_update_company_tool(update_company_uc))
            log.debug("[prepare_tools] build_update_company_tool OK")
        except Exception:
            log.error("[prepare_tools] build_update_company_tool failed", exc_info=True)

    # Social scraping tool
    if has_scrape_uc:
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
        log.info(
            "[prepare_tools] scrape_all_uc is None, scrape_social tool not registered"
        )

    # Credit/risk tools
    if has_risk_service:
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

    if tools_list:
        log.info("[prepare_tools] Registered tools: %s", tools_list)
    else:
        log.warning("[prepare_tools] No tools to register")

    # Hacer bind_tools y DEVOLVER el wrapper resultante
    bound_llm = llm
    if tools:
        try:
            bound_llm = llm.bind_tools(tools, tool_choice="auto")
            log.info("[prepare_tools] Tools bound to LLM | count=%d", len(tools))
        except Exception:
            log.error("[prepare_tools] bind_tools failed", exc_info=True)
    else:
        log.warning("[prepare_tools] No tools to bind!")

    # Guardar en cache
    _TOOL_MAP_CACHE[ck] = tool_map

    log.info(
        "[prepare_tools] Tool preparation complete | total_tools=%d cache_key=%s",
        len(tool_map),
        ck,
    )
    return bound_llm, tool_map


__all__ = ["prepare_tools"]
