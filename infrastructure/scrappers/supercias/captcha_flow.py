from __future__ import annotations

from typing import Any, Dict, TYPE_CHECKING
from playwright.async_api import TimeoutError as PlaywrightTimeoutError
from .playwright_helpers import wait_submit_result_state

if TYPE_CHECKING:  # pragma: no cover
    from .supercias_scrapper_config import SuperciasScraperConfig
    from playwright.async_api import Page
    from .supercias_playwright_scraper import SuperciasPlaywrightScraper


async def solve_and_submit_with_retries(
    scraper: "SuperciasPlaywrightScraper", page: "Page"
) -> bool:
    logger = scraper.logger
    selectors = scraper.SELECTORS
    logger.debug(
        "[supercias_pw:captcha] Iniciando proceso captcha (max %s reintentos)",
        scraper.MAX_CAPTCHA_RETRIES,
    )
    await page.wait_for_selector(selectors["captcha_image"], timeout=10000)
    await page.wait_for_selector(selectors["captcha_input"], timeout=10000)
    for attempt in range(1, scraper.MAX_CAPTCHA_RETRIES + 1):
        logger.debug("[supercias_pw:captcha] Intento %s", attempt)
        await ensure_hidden_fields(scraper, page)
        captcha_text = await scraper._handle_captcha(page)  # noqa: SLF001
        logger.debug("[supercias_pw:captcha] Texto captcha extraído='%s'", captcha_text)
        if not captcha_text:
            logger.info("Captcha vacío; no se enviará este intento.")
            continue
        await scraper._fill_captcha(page, captcha_text)  # noqa: SLF001
        await scraper._captcha_solver().dispatch_events(page)  # noqa: SLF001
        await click_consult_button(scraper, page)
        await handle_processing_overlay(scraper, page)
        state = await wait_submit_result_state(page, 20000, scraper.logger)
        if state.get("ok"):
            logger.info("Submit exitoso, redirigido a información de compañía.")
            return True
        logger.info(
            f"Intento {attempt}: submit no exitoso. hasMsg={state.get('hasMsg')}"
        )
        await maybe_wait_captcha_refresh(scraper, page, state)
    logger.warning("[supercias_pw:captcha] Fallaron todos los intentos de captcha")
    return False


async def click_consult_button(
    scraper: "SuperciasPlaywrightScraper", page: "Page"
) -> None:
    logger = scraper.logger
    logger.debug("[supercias_pw:form] Click en botón Consultar...")
    btn = page.locator(scraper.SELECTORS["consult_buttons"])
    await btn.wait_for(state="attached", timeout=20000)
    el = await btn.element_handle()
    await page.wait_for_function(
        "el => el && !el.disabled && !el.classList.contains('ui-state-disabled')",
        arg=el,
        timeout=15000,
    )
    try:
        await page.evaluate(
            "el => { el.scrollIntoView({block:'center'}); el.click(); }", el
        )
        logger.debug("[supercias_pw:form] Click principal ejecutado")
    except Exception:
        try:
            await btn.click(force=True)
            logger.debug("[supercias_pw:form] Click alternativo force=True ejecutado")
        except Exception as e:  # pragma: no cover
            logger.warning(f"Fallo al intentar click del botón: {e}")


async def handle_processing_overlay(
    scraper: "SuperciasPlaywrightScraper", page: "Page"
) -> None:
    overlay_selector = scraper.SELECTORS["overlay_mask"]
    logger = scraper.logger
    try:
        overlay = page.locator(overlay_selector)
        await overlay.wait_for(state="visible", timeout=5000)
        logger.debug("[supercias_pw:overlay] Overlay visible")
        try:
            await overlay.wait_for(state="detached", timeout=15000)
            logger.debug("[supercias_pw:overlay] Overlay desapareció")
        except PlaywrightTimeoutError:
            logger.debug(
                "[supercias_pw:overlay] Overlay no se ocultó a tiempo (continuando)"
            )
    except PlaywrightTimeoutError:
        logger.debug("[supercias_pw:overlay] Overlay no apareció (ok)")


async def maybe_wait_captcha_refresh(
    scraper: "SuperciasPlaywrightScraper", page: "Page", state: Dict[str, Any]
) -> None:
    logger = scraper.logger
    prev_src = state.get("captchaSrc")
    try:
        await page.wait_for_function(
            f"""() => {{
             const el = document.getElementById('frmBusquedaCompanias:captchaImage');
             return el && el.getAttribute('src') !== {repr(prev_src)};
           }}""",
            timeout=8000,
        )
        logger.debug("[supercias_pw:captcha] Imagen captcha refrescada")
    except PlaywrightTimeoutError:
        logger.debug("[supercias_pw:captcha] Imagen captcha NO refrescó en tiempo")


async def ensure_hidden_fields(
    scraper: "SuperciasPlaywrightScraper", page: "Page"
) -> None:
    logger = scraper.logger
    logger.debug("[supercias_pw:form] Rellenando campos ocultos...")
    await page.evaluate(
        """
        () => {
            const set = (id, val) => {
                const el = document.getElementById(id);
                if (el) el.value = val;
            };
            set('frmBusquedaCompanias:browser', navigator.userAgent || 'Chrome');
            set('frmBusquedaCompanias:altoBrowser', String(window.innerHeight || 800));
            set('frmBusquedaCompanias:anchoBrowser', String(window.innerWidth || 1280));
            set('frmBusquedaCompanias:menuDispositivoMovil', 'hidden');
        }
        """
    )


__all__ = [
    "solve_and_submit_with_retries",
    "click_consult_button",
    "handle_processing_overlay",
    "maybe_wait_captcha_refresh",
    "ensure_hidden_fields",
]
