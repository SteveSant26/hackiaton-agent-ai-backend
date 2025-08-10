from __future__ import annotations

import json
from typing import Any, Optional, TYPE_CHECKING
from playwright.async_api import TimeoutError as PlaywrightTimeoutError

if TYPE_CHECKING:  # pragma: no cover
    from playwright.async_api import Page
    from .supercias_playwright_scraper import SuperciasPlaywrightScraper


async def select_ruc_radio(scraper: "SuperciasPlaywrightScraper", page: "Page") -> None:
    logger = scraper.logger
    logger.debug("[supercias_pw:form] Seleccionando opción de búsqueda por RUC...")
    await page.locator(scraper.SELECTORS["ruc_label"]).click()
    radio = await get_input_from_label_for(scraper, page, "R.U.C.")
    if radio and not await element_is_checked(scraper, radio):
        try:
            await radio.click()
        except Exception:
            await page.locator(scraper.SELECTORS["ruc_label"]).click()
    if radio:
        await page.wait_for_function(
            "el => !!el && el.checked === true", arg=radio, timeout=8000
        )
    await wait_ruc_input_ready(scraper, page)


async def wait_ruc_input_ready(
    scraper: "SuperciasPlaywrightScraper", page: "Page"
) -> bool:
    logger = scraper.logger
    logger.debug("[supercias_pw:form] Esperando input RUC listo...")
    try:
        el = await first_handle(scraper, page, scraper.SELECTORS["ruc_input"])
        for _ in range(24):
            if await element_ready_like_ruc_input(scraper, el):
                logger.debug("[supercias_pw:form] Input RUC listo")
                return True
            await page.wait_for_timeout(500)
        logger.debug("[supercias_pw:form] Timeout esperando input RUC listo")
        return False
    except PlaywrightTimeoutError:
        logger.debug("[supercias_pw:form] No se encontró input RUC (timeout)")
        return False


async def type_ruc_and_select_autocomplete(
    scraper: "SuperciasPlaywrightScraper", page: "Page", ruc: str
) -> None:
    logger = scraper.logger
    logger.debug("[supercias_pw:form] Llenando RUC=%s y esperando autocomplete", ruc)
    ruc_input_selector = scraper.SELECTORS["ruc_input"]
    panel_selector = scraper.SELECTORS["autocomplete_panel"]
    await page.locator(ruc_input_selector).wait_for(state="visible", timeout=10000)
    ruc_input = page.locator(ruc_input_selector).first
    await ruc_input.fill("")
    await ruc_input.type(ruc, delay=40)
    panel = page.locator(panel_selector)
    try:
        await panel.wait_for(state="visible", timeout=6000)
        await panel.locator("li").first.click()
        logger.debug("[supercias_pw:form] Autocomplete seleccionado")
    except PlaywrightTimeoutError:
        await ruc_input.press("Tab")
        logger.debug("[supercias_pw:form] Autocomplete no visible -> Tab")
    await page.wait_for_function(
        """
     (xp) => {
       const it = document.evaluate(xp, document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null);
       const el = it.singleNodeValue;
       return !!el && (el.textContent || '').trim().length > 0;
     }
     """,
        arg=scraper.SELECTORS["company_selected_panel"],
        timeout=8000,
    )
    logger.debug("[supercias_pw:form] Panel de compañía seleccionado OK")


async def first_handle(scraper: "SuperciasPlaywrightScraper", page: "Page", xpath: str):
    scraper.logger.debug("[supercias_pw:handle] Buscando primer handle xpath=%s", xpath)
    loc = page.locator(xpath)
    await loc.first.wait_for(state="attached", timeout=15000)
    return await loc.first.element_handle()


async def get_input_from_label_for(
    scraper: "SuperciasPlaywrightScraper", page: "Page", label_text: str
) -> Optional[Any]:
    logger = scraper.logger
    logger.debug("[supercias_pw:form] Buscando input for label=%s", label_text)
    label = page.locator(f"//label[normalize-space()={json.dumps(label_text)}]").first
    await label.wait_for(state="attached", timeout=10000)
    for_attr = await label.get_attribute("for")
    if not for_attr:
        logger.debug(
            "[supercias_pw:form] Label sin atributo 'for' label=%s", label_text
        )
        return None
    safe_for_attr = for_attr.replace(":", "\\:")
    return await page.query_selector(f"#{safe_for_attr}")


async def element_is_checked(scraper: "SuperciasPlaywrightScraper", el_handle) -> bool:
    if not el_handle:
        return False
    try:
        val = await el_handle.evaluate("el => !!el.checked")
        scraper.logger.debug("[supercias_pw:form] element_is_checked=%s", val)
        return val
    except Exception:
        return False


async def element_ready_like_ruc_input(
    scraper: "SuperciasPlaywrightScraper", el_handle
) -> bool:
    if not el_handle:
        return False
    try:
        ready = await el_handle.evaluate(
            """
        el => {
          const ph = (el.placeholder || '').toUpperCase();
          const placeholderOk = ph.includes('R.U.C');
          const lengthOk = Number(el.maxLength || 0) >= 10;
          return placeholderOk || lengthOk;
        }
     """
        )
        if ready:
            scraper.logger.debug("[supercias_pw:form] RUC input heuristics OK")
        return ready
    except Exception:
        return False


__all__ = [
    "select_ruc_radio",
    "wait_ruc_input_ready",
    "type_ruc_and_select_autocomplete",
    "first_handle",
    "get_input_from_label_for",
    "element_is_checked",
    "element_ready_like_ruc_input",
]
