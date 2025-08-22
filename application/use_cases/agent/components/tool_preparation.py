from __future__ import annotations

from typing import Any, Dict, Tuple, List, Callable, Optional
import re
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


def _detect_ruc(text: Optional[str]) -> bool:
    if not text:
        return False
    try:
        return bool(re.search(r"\b\d{13}\b", text))
    except Exception:
        return False


def _detect_social(text: Optional[str]) -> bool:
    if not text:
        return False
    try:
        text_l = text.lower()
    except Exception:
        return False
    url_kws = ("linkedin.com", "facebook.com", "instagram.com", "twitter.com", "x.com", "tiktok.com")
    if any(kw in text_l for kw in url_kws):
        return True
    social_kw = ("linkedin", "facebook", "instagram", "twitter", "tiktok", "redes sociales")
    if any(kw in text_l for kw in social_kw):
        return True
    try:
        if re.search(r"@[A-Za-z0-9_.-]{3,30}", text):
            return True
    except Exception:
        return False
    return False


def _detect_credit_intent(text: Optional[str]) -> bool:
    if not text:
        return False
    txt = text.lower()
    keywords = ("préstamo", "prestamo", "financiamiento", "simular", "escenario", "tasa", "crédito", "credito")
    return any(k in txt for k in keywords)


def _build_tools(
    *,
    want_company: bool,
    want_update: bool,
    want_social: bool,
    want_risk: bool,
    company_profile_uc: Any,
    update_company_uc: Any,
    risk_scoring_service: Any,
    scrape_all_uc: Any,
    scrape_single_factory: Optional[Callable[[str], Any]],
    log: logging.Logger,
) -> List[Any]:
    tools: List[Any] = []
    if want_company:
        try:
            tools.append(build_company_profile_tool(company_profile_uc))
            log.debug("[prepare_tools] build_company_profile_tool OK")
        except Exception:
            log.error("[prepare_tools] build_company_profile_tool failed", exc_info=True)
    if want_update:
        try:
            tools.append(build_update_company_tool(update_company_uc))
            log.debug("[prepare_tools] build_update_company_tool OK")
        except Exception:
            log.error("[prepare_tools] build_update_company_tool failed", exc_info=True)
    if want_social:
        try:
            log.debug("[prepare_tools] Building scrape_social_tool")
            scrape_tool = build_scrape_social_tool(
                scrape_all_uc, log, scrape_single_factory=scrape_single_factory
            )
            tools.append(scrape_tool)
            log.debug("[prepare_tools] scrape_social_tool added successfully")
        except Exception as e:
            log.error("[prepare_tools] build_scrape_social_tool failed: %s", e, exc_info=True)
    if want_risk and risk_scoring_service is not None:
        try:
            tools.append(build_credit_analysis_tool(risk_scoring_service))
            tools.append(build_credit_scenario_tool())
            log.debug("[prepare_tools] credit tools registered successfully")
        except Exception as e:
            log.error("[prepare_tools] credit tools registration failed: %s", e, exc_info=True)
    elif want_risk and risk_scoring_service is None:
        log.warning("[prepare_tools] Credit intent detected but risk service is None; skipping credit tools")
    return tools


def _compute_wants(
    *,
    has_company_uc: bool,
    has_update_uc: bool,
    has_risk_service: bool,
    has_scrape_uc: bool,
    user_text: Optional[str],
) -> tuple[bool, bool, bool, bool]:
    detected_ruc = _detect_ruc(user_text)
    detected_social = _detect_social(user_text)
    use_risk = has_risk_service and _detect_credit_intent(user_text)
    want_company = has_company_uc and (detected_ruc or not user_text)
    want_update = has_update_uc and (detected_ruc or not user_text)
    want_social = has_scrape_uc and (detected_social or not user_text)
    want_risk = has_risk_service and use_risk
    if not (want_company or want_update or want_social or want_risk) and has_scrape_uc:
        want_social = True
    return want_company, want_update, want_social, want_risk


def _handle_cache_hit(
    ck: str, llm: Any, log: logging.Logger
) -> Optional[tuple[Any, Dict[str, Any]]]:
    if ck not in _TOOL_MAP_CACHE:
        return None
    tool_map = _TOOL_MAP_CACHE[ck]
    log.info(
        "[prepare_tools] Cache HIT (tool_map) | tools=%d keys=%s",
        len(tool_map),
        list(tool_map.keys()),
    )
    if not tool_map:
        log.info("[prepare_tools] Cached tool_map is empty; bypassing cache and rebuilding")
        _TOOL_MAP_CACHE.pop(ck, None)
        return None
    try:
        llm = llm.bind_tools(list(tool_map.values()), tool_choice="auto")
        log.info("[prepare_tools] Tools bound to LLM (cached map)")
    except Exception:
        log.error("[prepare_tools] bind_tools failed on cached map", exc_info=True)
    log.info("[prepare_tools] Tool preparation complete (cached)")
    return llm, tool_map


def _bind_and_cache(
    llm: Any, tools: List[Any], ck: str, log: logging.Logger
) -> tuple[Any, Dict[str, Any]]:
    tool_map = {t.name: t for t in tools}
    tools_list = list(tool_map.keys())
    if tools_list:
        log.info("[prepare_tools] Registered tools: %s", tools_list)
    else:
        log.warning("[prepare_tools] No tools to register")

    if tools:
        try:
            llm = llm.bind_tools(tools, tool_choice="auto")
            log.info("[prepare_tools] Tools bound to LLM | count=%d", len(tools))
        except Exception:
            log.error("[prepare_tools] bind_tools failed", exc_info=True)
    else:
        log.warning("[prepare_tools] No tools to bind!")

    if tool_map:
        _TOOL_MAP_CACHE[ck] = tool_map
    log.info(
        "[prepare_tools] Tool preparation complete | total_tools=%d cache_key=%s",
        len(tool_map),
        ck,
    )
    return llm, tool_map


@log_execution(include_args=False, include_result=True, log_level="INFO")
@log_performance(threshold_seconds=1.0)
def prepare_tools(
    logger,
    llm: Any,
    company_profile_uc,
    update_company_uc=None,
    risk_scoring_service=None,
    scrape_all_uc=None,
    *,
    scrape_single_factory: Optional[Callable[[str], Any]] = None,
    user_text: Optional[str] = None,
) -> Tuple[Any, Dict[str, Any]]:
    """
    Registra herramientas y retorna (llm, tool_map).

    Notas:
        - Reasignamos `llm = llm.bind_tools(...)` para usar el runnable con herramientas.
          El wrapper preserva `.stream()` y `.invoke()` mediante `RunnableChatWrapper`.
        - Cache opcional de tool_map para reducir latencia.
    """
    log = logger or logging.getLogger("agent.prepare_tools")

    has_company_uc = company_profile_uc is not None
    has_update_uc = update_company_uc is not None
    has_risk_service = risk_scoring_service is not None
    has_scrape_uc = scrape_all_uc is not None or scrape_single_factory is not None

    want_company, want_update, want_social, want_risk = _compute_wants(
        has_company_uc=has_company_uc,
        has_update_uc=has_update_uc,
        has_risk_service=has_risk_service,
        has_scrape_uc=has_scrape_uc,
        user_text=user_text,
    )

    # Fallback: si no se detecta ninguna intención, habilitar scraping social por defecto
    if not (want_company or want_update or want_social or want_risk) and has_scrape_uc:
        log.debug("[prepare_tools] No tool intent detected; enabling default social scraping tool")
        want_social = True

    ck = f"company={want_company}|update={want_update}|risk={want_risk}|scrape={want_social}"

    log.debug(
        "[prepare_tools] Starting tool preparation | want_company=%s want_update=%s want_risk=%s want_scrape=%s cache_key=%s",
        want_company,
        want_update,
        want_risk,
        want_social,
        ck,
    )

    # ---- Cache hit: reusar tool_map y evitar re-construir herramientas ----
    cached = _handle_cache_hit(ck, llm, log)
    if cached is not None:
        return cached

    tools: List[Any] = []

    # Company profile tools
    if want_company:
        try:
            tools.append(build_company_profile_tool(company_profile_uc))
            log.debug("[prepare_tools] build_company_profile_tool OK")
        except Exception:
            log.error(
                "[prepare_tools] build_company_profile_tool failed", exc_info=True
            )

    if want_update:
        try:
            tools.append(build_update_company_tool(update_company_uc))
            log.debug("[prepare_tools] build_update_company_tool OK")
        except Exception:
            log.error("[prepare_tools] build_update_company_tool failed", exc_info=True)

    # Social scraping tool
    if want_social:
        try:
            log.debug("[prepare_tools] Building scrape_social_tool")
            scrape_tool = build_scrape_social_tool(
                scrape_all_uc, log, scrape_single_factory=scrape_single_factory
            )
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
    if want_risk and risk_scoring_service is not None:
        try:
            tools.append(build_credit_analysis_tool(risk_scoring_service))
            tools.append(build_credit_scenario_tool())
            log.debug("[prepare_tools] credit tools registered successfully")
        except Exception as e:  # pragma: no cover
            log.error(
                "[prepare_tools] credit tools registration failed: %s", e, exc_info=True
            )
    elif want_risk and risk_scoring_service is None:
        log.warning("[prepare_tools] Credit intent detected but risk service is None; skipping credit tools")
    else:
        log.debug("[prepare_tools] skipping credit tools; no credit intent detected")

    return _bind_and_cache(llm, tools, ck, log)


__all__ = ["prepare_tools"]
