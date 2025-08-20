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
from application.agent.tools.social_tools import (
    build_scrape_social_tool,
)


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
    if logger:
        logger.debug("[prepare_tools] Starting tool preparation")
    else:
        print("[prepare_tools] === INICIANDO PREPARACIÓN DE HERRAMIENTAS ===")
    
    tools = []
    
    # Company profile tools
    if company_profile_uc is not None:
        try:
            tools.append(build_company_profile_tool(company_profile_uc))
        except Exception:  # pragma: no cover
            error_msg = "[prepare_tools] build_company_profile_tool failed"
            if logger:
                logger.exception(error_msg, exc_info=True)
            else:
                print(error_msg)
                
    if update_company_uc is not None:
        try:
            tools.append(build_update_company_tool(update_company_uc))
        except Exception:  # pragma: no cover
            error_msg = "[prepare_tools] build_update_company_tool failed"
            if logger:
                logger.exception(error_msg, exc_info=True)
            else:
                print(error_msg)
    
    # Social scraping tool        
    if scrape_all_uc is not None:
        try:
            if logger:
                logger.debug("[prepare_tools] Building scrape_social_tool")
            else:
                print("[prepare_tools] Building scrape_social_tool...")
                
            scrape_tool = build_scrape_social_tool(scrape_all_uc, logger)
            tools.append(scrape_tool)
            
            if logger:
                logger.debug("[prepare_tools] scrape_social_tool added successfully")
            else:
                print("[prepare_tools] scrape_social_tool added successfully")
                
        except Exception as e:  # pragma: no cover
            error_msg = f"[prepare_tools] build_scrape_social_tool failed: {e}"
            if logger:
                logger.exception(error_msg, exc_info=True)
            else:
                print(error_msg)
    else:
        warning_msg = "[prepare_tools] scrape_all_uc is None, scrape_social tool not registered"
        if logger:
            logger.warning(warning_msg)
        else:
            print(warning_msg)
    
    # Credit/risk tools are agent-only; register if service provided
    if risk_scoring_service is not None:
        try:
            tools.append(build_credit_analysis_tool(risk_scoring_service))
            tools.append(build_credit_scenario_tool())
            if logger:
                logger.debug("[prepare_tools] credit tools registered successfully")
            else:
                print("[prepare_tools] credit tools registered successfully")
        except Exception as e:  # pragma: no cover
            error_msg = f"[prepare_tools] credit tools registration failed: {e}"
            if logger:
                logger.exception(error_msg, exc_info=True)
            else:
                print(error_msg)
                import traceback
                print(traceback.format_exc())
    
    tool_map = {t.name: t for t in tools}
    
    tools_list = list(tool_map.keys())
    if logger:
        logger.debug(f"[prepare_tools] Registered tools: {tools_list}")
    else:
        print(f"[prepare_tools] Registered tools: {tools_list}")
    
    if tools:
        if logger:
            logger.debug("[prepare_tools] binding_tools count=%s", len(tools))
        else:
            print(f"[prepare_tools] binding_tools count={len(tools)}")
        llm = llm.bind_tools(tools, tool_choice="auto")
    else:
        warning_msg = "[prepare_tools] No tools to bind!"
        if logger:
            logger.warning(warning_msg)
        else:
            print(warning_msg)
            
    return llm, tool_map


__all__ = ["prepare_tools"]
