"""Playwright-based Supercias company scraper (canonical filename).

Implementación unificada (antes vivía en ``supercias_scrapper.py`` con un typo
en el nombre). Si necesitas scraping robusto (captcha + JSF + interacción
dinámica) utiliza esta clase. Para intentos HTTP ligeros existe
``supercias_scraper.py``.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from playwright.async_api import Browser, Page
from playwright.async_api import TimeoutError as PlaywrightTimeoutError
from playwright.async_api import async_playwright

from application.mixins.logging_mixin import LoggingMixin
from domain.interfaces.company_scrapper import ICompanyDataSource

from .supercias import (
    SUPERCIAS_SELECTORS,
    CaptchaSolver,
    SuperciasScraperConfig,
    none_if_no_aplica,
    normalize_date,
    yn_to_bool,
)
from .supercias.playwright_helpers import value_or_text
from .supercias.captcha_flow import (
    solve_and_submit_with_retries as captcha_solve_and_submit,
)
from .supercias.form_helpers import (
    select_ruc_radio as helper_select_ruc_radio,
    type_ruc_and_select_autocomplete as helper_type_ruc_and_select_autocomplete,
)
from .supercias.cache_helpers import (
    cache_path as helper_cache_path,
    load_cached_if_fresh as helper_load_cached_if_fresh,
    save_cache as helper_save_cache,
)


class SuperciasPlaywrightScraper(ICompanyDataSource, LoggingMixin):
    BASE_URL = "https://appscvsgen.supercias.gob.ec/consultaCompanias/societario/busquedaCompanias.jsf"
    MAX_CAPTCHA_RETRIES = 2
    SELECTORS = SUPERCIAS_SELECTORS

    def __init__(self, config: Optional[SuperciasScraperConfig] = None, **overrides):
        if config is None:
            config = SuperciasScraperConfig()
        for key, value in overrides.items():
            if hasattr(config, key):
                if key == "save_dir" and value is not None:
                    value = Path(value)
                setattr(config, key, value)
        self.config = config
        if self.config.save_dir:
            self.config.save_dir.mkdir(parents=True, exist_ok=True)
        self.logger.debug(
            "[supercias_pw:init] Config -> headless=%s cache_ttl=%s save_dir=%s navigation_timeout_ms=%s",
            self.config.headless,
            self.config.cache_ttl_seconds,
            self.config.save_dir,
            self.config.navigation_timeout_ms,
        )

    async def get_company_info_by_ruc(self, ruc: str, *, force_refresh: bool = False) -> Dict[str, Any]:  # type: ignore[override]
        ruc = (ruc or "").strip()
        self.logger.info(
            "[supercias_pw] Inicio scraping ruc=%s force_refresh=%s", ruc, force_refresh
        )
        if not ruc:
            return {}
        if not force_refresh:
            cached = self._load_cached_if_fresh(ruc)
            if cached is not None:
                self.logger.info(
                    "[supercias_pw] Cache HIT ruc=%s fetched_at=%s",
                    ruc,
                    cached.get("_fetched_at") or cached.get("fetched_at"),
                )
                cached["_cache_hit"] = True
                return cached
        else:
            self.logger.debug("[supercias_pw] force_refresh activo, se ignora caché")
        async with self._browser_session() as (_browser, page):
            try:
                self.logger.debug("[supercias_pw] Navegación inicial...")
                await self._navigate_initial(page)
                self.logger.debug("[supercias_pw] Seleccionando radio RUC...")
                await helper_select_ruc_radio(self, page)
                self.logger.debug("[supercias_pw] Escribiendo RUC + autocomplete...")
                await helper_type_ruc_and_select_autocomplete(self, page, ruc)
                self.logger.debug(
                    "[supercias_pw] Resolviendo captcha y enviando formulario..."
                )
                success = await captcha_solve_and_submit(self, page)
                if not success:
                    raise PlaywrightTimeoutError(
                        "No se pudo pasar captcha tras reintentos."
                    )
                self.logger.debug(
                    "[supercias_pw] Esperando redirección a página de información..."
                )
                await page.wait_for_url(
                    "**/informacionCompanias*.jsf",
                    timeout=self.config.navigation_timeout_ms,
                )
                self.logger.debug("[supercias_pw] Recolectando datos de compañía...")
                data = await self._collect_company_data(page, ruc)
            except PlaywrightTimeoutError as e:
                self.logger.warning(f"Timeout obteniendo datos para RUC={ruc}: {e}")
                data = {"tax_id": ruc, "error": "timeout"}
            except Exception as e:  # pragma: no cover
                self.logger.error(f"Error scraping RUC={ruc}: {e}")
                data = {"tax_id": ruc, "error": str(e)}
        self.logger.info(
            f"[supercias_pw] Fin scraping ruc={ruc} keys_count={len(data)} error={data.get('error')}"
        )
        if self.config.save_dir and data:
            self._save_cache(ruc, data)
        return data

    # ---- Caché ----
    def _cache_path(self, ruc: str) -> Optional[Path]:  # mantener compatibilidad interna
        return helper_cache_path(self, ruc)

# _load_cached_if_fresh: ignora si trae error
    def _load_cached_if_fresh(self, ruc: str) -> Optional[Dict[str, Any]]:
        return helper_load_cached_if_fresh(self, ruc)


    def _save_cache(self, ruc: str, data: Dict[str, Any]) -> None:
        helper_save_cache(self, ruc, data)

    # ---- Context manager navegador ----
    class _BrowserAsyncContext:
        def __init__(
            self, parent: "SuperciasPlaywrightScraper", launch_cb: Callable[[], Any]
        ):
            self._parent = parent
            self._launch_cb = launch_cb
            self.browser: Browser | None = None
            self.page: Page | None = None

        async def __aenter__(self) -> Tuple[Browser, Page]:  # type: ignore
            self.browser, self.page = await self._launch_cb()
            assert self.browser and self.page
            return self.browser, self.page

        async def __aexit__(self, exc_type, exc, tb) -> None:  # type: ignore
            if self.browser:
                try:
                    await self.browser.close()
                except Exception:
                    pass
            pw = getattr(self._parent, "_playwright", None)
            if pw:
                try:
                    await pw.stop()
                except Exception:
                    pass

    def _browser_session(self) -> "SuperciasPlaywrightScraper._BrowserAsyncContext":
        return self._BrowserAsyncContext(self, self._launch_browser)

    async def _launch_browser(self):
        self.logger.debug(
            "[supercias_pw] Lanzando Playwright + browser chromium headless=%s",
            self.config.headless,
        )
        self._playwright = await async_playwright().start()
        browser = await self._playwright.chromium.launch(headless=self.config.headless)
        page = await browser.new_page()
        self.logger.debug("[supercias_pw] Browser listo. Nueva página creada.")
        return browser, page

    async def _navigate_initial(self, page: Page) -> None:
        self.logger.info("Iniciando navegación a página principal Supercias...")
        await page.goto(self.BASE_URL, wait_until="domcontentloaded")
        self.logger.info("Página cargada (domcontentloaded).")

    async def _collect_company_data(self, page: Page, ruc: str) -> Dict[str, Any]:
        self.logger.debug("[supercias_pw:data] Colectando campos básicos ruc=%s", ruc)
        s = self.SELECTORS
        business_name = await value_or_text(page, s["business_name"], self.logger)
        legal_status = await value_or_text(page, s["legal_status"], self.logger)
        ciiu = await value_or_text(page, s["ciiu"], self.logger)
        company_type = await value_or_text(page, s["company_type"], self.logger)
        incorporation_date_raw = await value_or_text(page, s["incorporation_date"], self.logger)
        incorporation_date = normalize_date(incorporation_date_raw)
        street = await value_or_text(page, s["address_street"], self.logger)
        number = await value_or_text(page, s["address_number"], self.logger)
        province = await value_or_text(page, s["address_province"], self.logger)
        address = ", ".join([p.strip() for p in [street, number, province] if p and p.strip()])
        representative = ""
        try:
            self.logger.debug("[supercias_pw:data] Intentando abrir datos de representante...")
            await page.locator(s["representative_button"]).click()
            await page.locator(s["representative_name"]).first.wait_for(state="visible", timeout=10000)
            representative = await value_or_text(page, s["representative_name"], self.logger)
        except Exception:
            self.logger.debug("[supercias_pw:data] Representante no disponible o fallo al abrir modal")
        self.logger.debug("[supercias_pw:data] Colectando información adicional...")
        additional = await self._get_aditional_data(page)
        self.logger.debug("[supercias_pw:data] Datos básicos recolectados ruc=%s", ruc)
        return {
            "tax_id": ruc,
            "business_name": business_name,
            "legal_status": legal_status,
            "ciiu": ciiu,
            "company_type": company_type,
            "incorporation_date": incorporation_date,
            "address": address,
            "representative": representative,
            "source_url": page.url,
            "additional": additional,
        }

    async def _get_aditional_data(self, page: Page):
        self.logger.debug(
            "[supercias_pw:data] Abriendo pestaña Información adicional..."
        )
        await self._ensure_additional_info_open(page)
        s = self.SELECTORS

        async def _yn(key: str):
            val = await value_or_text(page, s[key], self.logger)
            return yn_to_bool(val)

        async def _raw(key: str):
            return await value_or_text(page, s[key], self.logger)

        is_state_supplier = await _yn("is_state_supplier")
        offers_remittances = await _yn("offers_remittances")
        sells_on_credit = await _yn("sells_on_credit")
        belongs_to_mv = await _yn("belongs_to_mv")
        is_public_interest = await _yn("is_public_interest")
        is_bic = await _yn("is_bic")
        bic_since_year = none_if_no_aplica(await _raw("bic_since_year"))
        bic_impact_areas = none_if_no_aplica(await _raw("bic_impact_areas"))
        judicial_disposition = (await _raw("judicial_disposition")) or None
        last_corp_update_at = (await _raw("last_corp_update_at")) or None
        is_foreign_domiciled = await _yn("is_foreign_domiciled")
        self.logger.debug(
            "[supercias_pw:data] Campos adicionales: proveedor_estado=%s remesas=%s credito=%s mv=%s interes_publico=%s bic=%s",  # noqa: E501
            is_state_supplier,
            offers_remittances,
            sells_on_credit,
            belongs_to_mv,
            is_public_interest,
            is_bic,
        )
        return {
            "is_state_supplier": is_state_supplier,
            "offers_remittances": offers_remittances,
            "sells_on_credit": sells_on_credit,
            "belongs_to_mv": belongs_to_mv,
            "is_public_interest": is_public_interest,
            "is_bic": is_bic,
            "bic_since_year": bic_since_year,
            "bic_impact_areas": bic_impact_areas,
            "judicial_disposition": judicial_disposition,
            "last_corp_update_at": last_corp_update_at,
            "is_foreign_domiciled": is_foreign_domiciled,
        }

    # Wrappers eliminados: se usan helpers directamente en get_company_info_by_ruc o en módulos auxiliares.

    # Eliminados wrappers _safe_text y _value_or_text; usar helpers directamente donde se necesiten.

    async def _handle_captcha(self, page: Page) -> str:
        return await self._captcha_solver().solve(page)

    async def _fill_captcha(self, page: Page, captcha_text: str) -> None:
        await self._captcha_solver().fill(page, captcha_text)

    def _captcha_solver(self) -> CaptchaSolver:
        if not hasattr(self, "__captcha_solver"):
            self.__captcha_solver = CaptchaSolver(
                logger=self.logger,
                config=self.config,
                save_dir=self.config.save_dir,
                image_selector=self.SELECTORS["captcha_image"],
                input_selector=self.SELECTORS["captcha_input"],
            )
        return self.__captcha_solver

    async def _ensure_additional_info_open(self, page: Page) -> None:
        self.logger.debug("[supercias_pw:ui] Abriendo tab Información adicional...")
        tab = page.get_by_role("tab", name=re.compile(r"Información\s+adicional", re.I))
        await tab.scroll_into_view_if_needed()
        await tab.click()
        panel_id = await tab.get_attribute("aria-controls")
        if not panel_id:
            await page.wait_for_timeout(300)
            await page.wait_for_function(
                """
                        () => {
                            const panels = Array.from(document.querySelectorAll('.ui-accordion-content'));
                            return panels.some(p => !p.classList.contains('ui-helper-hidden'));
                        }
                        """,
                timeout=5000,
            )
            return
        safe_panel_id = panel_id.replace(":", "\\:")
        panel_sel = f"#{safe_panel_id}"
        await page.wait_for_function(
            """
                 (sel) => {
                     const el = document.querySelector(sel);
                     if (!el) return false;
                     const notHidden = !el.classList.contains('ui-helper-hidden');
                     const ariaOk = el.getAttribute('aria-hidden') === 'false';
                     return notHidden || ariaOk;
                 }
                 """,
            arg=panel_sel,
            timeout=10000,
        )
        self.logger.debug("[supercias_pw:ui] Tab Información adicional abierta")

    # Element helper wrappers eliminados; se usan helpers directamente donde corresponde.


__all__ = ["SuperciasPlaywrightScraper"]
