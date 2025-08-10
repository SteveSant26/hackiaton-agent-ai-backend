from __future__ import annotations

"""Helper utilities for the Playwright-based Supercias scraper.

Extraído desde ``supercias_playwright_scraper.py`` para reducir tamaño del archivo
principal sin alterar la lógica. Todas las funciones aquí se mantienen puras o
simple thin-wrappers para evitar efectos colaterales inesperados.
"""

from typing import Any, Dict
from playwright.async_api import Page

# Element / value extraction -------------------------------------------------


async def value_or_text(
    page: Page, selector: str, logger
) -> str:  # pragma: no cover - thin wrapper
    """Replica exacta de _value_or_text pero como función libre.

    Se deja la instrumentación de logging intacta (llamando a logger.debug)
    para no perder trazas existentes.
    """
    logger.debug("[supercias_pw:value] Extrayendo selector=%s", selector)
    try:  # same structure as original method
        if selector.endswith("/text()") or selector.endswith("/@value"):
            result = await page.evaluate(
                "(xp) => { try { const r=document.evaluate(xp, document, null, XPathResult.STRING_TYPE, null); return r.stringValue || ''; } catch(e){ return ''; } }",
                selector,
            )
            return (result or "").strip()
        el = await page.query_selector(selector)
        if not el:
            logger.debug("[supercias_pw:value] No encontrado selector=%s", selector)
            return ""
        try:
            v = await el.input_value()
            if v:
                logger.debug(
                    "[supercias_pw:value] input_value selector=%s len=%s",
                    selector,
                    len(v),
                )
                return v.strip()
        except Exception:
            pass
        try:
            v = await el.get_attribute("value")
            if v:
                logger.debug(
                    "[supercias_pw:value] attr value selector=%s len=%s",
                    selector,
                    len(v),
                )
                return v.strip()
        except Exception:
            pass
        t = await el.text_content()
        if t:
            logger.debug(
                "[supercias_pw:value] text_content selector=%s len=%s",
                selector,
                len(t),
            )
        return (t or "").strip()
    except Exception:
        logger.debug("[supercias_pw:value] Error extrayendo selector=%s", selector)
        return ""


async def safe_text(
    page: Page, selector: str
) -> str:  # pragma: no cover - small wrapper
    try:
        t = await page.text_content(selector)
        return (t or "").strip()
    except Exception:
        return ""


# Submit result state evaluation ---------------------------------------------


async def wait_submit_result_state(
    page: Page, timeout_ms: int, logger
) -> Dict[str, Any]:
    handle = await page.wait_for_function(
        """
        () => {
            const st = {
                ok: false,
                hasMessages: false,
                hasMsg: false,
                captchaVisible: false,
                captchaSrc: null,
                error: null
            };
            try {
                st.ok = location.href.includes('informacionCompanias');
                const msgId = 'frmBusquedaCompanias:msgBusquedaCompanias';
                const msgContainer =
                    document.getElementById(msgId) ||
                    Array.from(document.querySelectorAll('[id$="msgBusquedaCompanias"]'))[0];
                if (msgContainer) {
                    const found = msgContainer.querySelector('.ui-messages-error, .ui-messages-warn');
                    st.hasMessages = !!found;
                    st.hasMsg = st.hasMessages;
                }
                const captchaImg =
                    document.getElementById('frmBusquedaCompanias:captchaImage') ||
                    Array.from(document.querySelectorAll('img[id$="captchaImage"]'))[0];
                if (captchaImg) {
                    const style = window.getComputedStyle(captchaImg);
                    st.captchaVisible = style && style.display !== 'none' && style.visibility !== 'hidden';
                    st.captchaSrc = captchaImg.getAttribute('src');
                }
            } catch (e) {
                st.error = (e && e.message) || String(e);
            }
            return st;
        }
        """,
        timeout=timeout_ms,
    )
    state: Dict[str, Any] = await handle.json_value()
    logger.debug(
        "[supercias_pw:submit] Estado submit -> ok=%s hasMessages=%s captchaVisible=%s error=%s",
        state.get("ok"),
        state.get("hasMessages"),
        state.get("captchaVisible"),
        state.get("error"),
    )
    return state


__all__ = [
    "value_or_text",
    "safe_text",
    "wait_submit_result_state",
]
