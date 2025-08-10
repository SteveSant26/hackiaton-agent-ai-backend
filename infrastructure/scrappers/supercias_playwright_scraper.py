"""Playwright-based Supercias company scraper (canonical filename).

Implementación unificada (antes vivía en ``supercias_scrapper.py`` con un typo
en el nombre). Si necesitas scraping robusto (captcha + JSF + interacción
dinámica) utiliza esta clase. Para intentos HTTP ligeros existe
``supercias_scraper.py``.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from datetime import datetime, timezone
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
                await self._select_ruc_radio(page)
                self.logger.debug("[supercias_pw] Escribiendo RUC + autocomplete...")
                await self._type_ruc_and_select_autocomplete(page, ruc)
                self.logger.debug(
                    "[supercias_pw] Resolviendo captcha y enviando formulario..."
                )
                success = await self._solve_and_submit_with_retries(page)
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
    def _cache_path(self, ruc: str) -> Optional[Path]:
        if not self.config.save_dir:
            return None
        return self.config.save_dir / f"{ruc}.json"

# _load_cached_if_fresh: ignora si trae error
    def _load_cached_if_fresh(self, ruc: str) -> Optional[Dict[str, Any]]:
        path = self._cache_path(ruc)
        if not path or not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None
        # nuevo: si el cache guarda un error, trátalo como MISS
        if data.get("error"):
            self.logger.debug("[supercias_pw:cache] MISS (tiene error) ruc=%s", ruc)
            return None
        ...
        return data


    def _save_cache(self, ruc: str, data: Dict[str, Any]) -> None:
        try:
            path = self._cache_path(ruc)
            if not path:
                return
            path.parent.mkdir(parents=True, exist_ok=True)
            if self.config.embed_fetched_at:
                data["_fetched_at"] = datetime.now(timezone.utc).isoformat()
            path.write_text(
                json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            self.logger.debug(
                "[supercias_pw:cache] Guardado JSON ruc=%s path=%s", ruc, path
            )
        except Exception as e:  # pragma: no cover
            self.logger.debug(f"No se pudo guardar JSON para {ruc}: {e}")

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
        business_name = await self._value_or_text(page, s["business_name"])
        legal_status = await self._value_or_text(page, s["legal_status"])
        ciiu = await self._value_or_text(page, s["ciiu"])
        company_type = await self._value_or_text(page, s["company_type"])
        incorporation_date_raw = await self._value_or_text(
            page, s["incorporation_date"]
        )
        incorporation_date = normalize_date(incorporation_date_raw)
        street = await self._value_or_text(page, s["address_street"])
        number = await self._value_or_text(page, s["address_number"])
        province = await self._value_or_text(page, s["address_province"])
        address = ", ".join(
            [p.strip() for p in [street, number, province] if p and p.strip()]
        )
        representative = ""
        try:
            self.logger.debug(
                "[supercias_pw:data] Intentando abrir datos de representante..."
            )
            await page.locator(s["representative_button"]).click()
            await page.locator(s["representative_name"]).first.wait_for(
                state="visible", timeout=10000
            )
            representative = await self._value_or_text(page, s["representative_name"])
        except Exception:
            self.logger.debug(
                "[supercias_pw:data] Representante no disponible o fallo al abrir modal"
            )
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
            val = await self._value_or_text(page, s[key])
            return yn_to_bool(val)

        async def _raw(key: str):
            return await self._value_or_text(page, s[key])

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

    async def _select_ruc_radio(self, page: Page) -> None:
        self.logger.debug(
            "[supercias_pw:form] Seleccionando opción de búsqueda por RUC..."
        )
        await page.locator(self.SELECTORS["ruc_label"]).click()
        radio = await self._get_input_from_label_for(page, "R.U.C.")
        if radio and not await self._element_is_checked(radio):
            try:
                await radio.click()
            except Exception:
                await page.locator(self.SELECTORS["ruc_label"]).click()
        if radio:
            await page.wait_for_function(
                "el => !!el && el.checked === true", arg=radio, timeout=8000
            )
        await self._wait_ruc_input_ready(page)

    async def _wait_ruc_input_ready(self, page: Page) -> bool:
        self.logger.debug("[supercias_pw:form] Esperando input RUC listo...")
        try:
            el = await self._first_handle(page, self.SELECTORS["ruc_input"])
            for _ in range(24):
                if await self._element_ready_like_ruc_input(el):
                    self.logger.debug("[supercias_pw:form] Input RUC listo")
                    return True
                await page.wait_for_timeout(500)
            self.logger.debug("[supercias_pw:form] Timeout esperando input RUC listo")
            return False
        except PlaywrightTimeoutError:
            self.logger.debug("[supercias_pw:form] No se encontró input RUC (timeout)")
            return False

    async def _type_ruc_and_select_autocomplete(self, page: Page, ruc: str) -> None:
        self.logger.debug(
            "[supercias_pw:form] Llenando RUC=%s y esperando autocomplete", ruc
        )
        ruc_input_selector = self.SELECTORS["ruc_input"]
        panel_selector = self.SELECTORS["autocomplete_panel"]
        await page.locator(ruc_input_selector).wait_for(state="visible", timeout=10000)
        ruc_input = page.locator(ruc_input_selector).first
        await ruc_input.fill("")
        await ruc_input.type(ruc, delay=40)
        panel = page.locator(panel_selector)
        try:
            await panel.wait_for(state="visible", timeout=6000)
            await panel.locator("li").first.click()
            self.logger.debug("[supercias_pw:form] Autocomplete seleccionado")
        except PlaywrightTimeoutError:
            await ruc_input.press("Tab")
            self.logger.debug("[supercias_pw:form] Autocomplete no visible -> Tab")
        await page.wait_for_function(
            """
         (xp) => {
           const it = document.evaluate(xp, document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null);
           const el = it.singleNodeValue;
           return !!el && (el.textContent || '').trim().length > 0;
         }
         """,
            arg=self.SELECTORS["company_selected_panel"],
            timeout=8000,
        )
        self.logger.debug("[supercias_pw:form] Panel de compañía seleccionado OK")

    async def _solve_and_submit_with_retries(self, page: Page) -> bool:
        self.logger.debug(
            "[supercias_pw:captcha] Iniciando proceso captcha (max %s reintentos)",
            self.MAX_CAPTCHA_RETRIES,
        )
        await page.wait_for_selector(self.SELECTORS["captcha_image"], timeout=10000)
        await page.wait_for_selector(self.SELECTORS["captcha_input"], timeout=10000)
        for attempt in range(1, self.MAX_CAPTCHA_RETRIES + 1):
            self.logger.debug("[supercias_pw:captcha] Intento %s", attempt)
            await self._ensure_hidden_fields(page)
            captcha_text = await self._handle_captcha(page)
            self.logger.debug(
                "[supercias_pw:captcha] Texto captcha extraído='%s'", captcha_text
            )
            if not captcha_text:
                self.logger.info("Captcha vacío; no se enviará este intento.")
                continue
            await self._fill_captcha(page, captcha_text)
            await self._captcha_solver().dispatch_events(page)
            await self._click_consult_button(page)
            await self._handle_processing_overlay(page)
            state = await self._wait_submit_result_state(page, timeout_ms=20000)
            if state.get("ok"):
                self.logger.info(
                    "Submit exitoso, redirigido a información de compañía."
                )
                return True
            self.logger.info(
                f"Intento {attempt}: submit no exitoso. hasMsg={state.get('hasMsg')}"
            )
            await self._maybe_wait_captcha_refresh(page, state)
        self.logger.warning(
            "[supercias_pw:captcha] Fallaron todos los intentos de captcha"
        )
        return False

    async def _click_consult_button(self, page: Page) -> None:
        self.logger.debug("[supercias_pw:form] Click en botón Consultar...")
        btn = page.locator(self.SELECTORS["consult_buttons"])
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
            self.logger.debug("[supercias_pw:form] Click principal ejecutado")
        except Exception:
            try:
                await btn.click(force=True)
                self.logger.debug(
                    "[supercias_pw:form] Click alternativo force=True ejecutado"
                )
            except Exception as e:  # pragma: no cover
                self.logger.warning(f"Fallo al intentar click del botón: {e}")

    async def _handle_processing_overlay(self, page: Page) -> None:
        overlay_selector = self.SELECTORS["overlay_mask"]
        try:
            overlay = page.locator(overlay_selector)
            await overlay.wait_for(state="visible", timeout=5000)
            self.logger.debug("[supercias_pw:overlay] Overlay visible")
            try:
                await overlay.wait_for(state="detached", timeout=15000)
                self.logger.debug("[supercias_pw:overlay] Overlay desapareció")
            except PlaywrightTimeoutError:
                self.logger.debug(
                    "[supercias_pw:overlay] Overlay no se ocultó a tiempo (continuando)"
                )
        except PlaywrightTimeoutError:
            self.logger.debug("[supercias_pw:overlay] Overlay no apareció (ok)")

    async def _maybe_wait_captcha_refresh(
        self, page: Page, state: Dict[str, Any]
    ) -> None:
        prev_src = state.get("captchaSrc")
        try:
            await page.wait_for_function(
                f"""() => {{
                 const el = document.getElementById('frmBusquedaCompanias:captchaImage');
                 return el && el.getAttribute('src') !== {repr(prev_src)};
               }}""",
                timeout=8000,
            )
            self.logger.debug("[supercias_pw:captcha] Imagen captcha refrescada")
        except PlaywrightTimeoutError:
            self.logger.debug(
                "[supercias_pw:captcha] Imagen captcha NO refrescó en tiempo"
            )
            # Continuar sin bloquear

    async def _wait_submit_result_state(self, page: Page, timeout_ms: int = 20000) -> Dict[str, Any]:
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
                    // ¿Nos redirigieron?
                    st.ok = location.href.includes('informacionCompanias');

                    // Contenedor de mensajes (evitar querySelector con ':')
                    const msgId = 'frmBusquedaCompanias:msgBusquedaCompanias';
                    const msgContainer =
                        document.getElementById(msgId) ||
                        Array.from(document.querySelectorAll('[id$="msgBusquedaCompanias"]'))[0];

                    if (msgContainer) {
                        const found = msgContainer.querySelector('.ui-messages-error, .ui-messages-warn');
                        st.hasMessages = !!found;
                        st.hasMsg = st.hasMessages;
                    }

                    // Imagen del captcha (mismo patrón)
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
        self.logger.debug(
            "[supercias_pw:submit] Estado submit -> ok=%s hasMessages=%s captchaVisible=%s error=%s",
            state.get("ok"),
            state.get("hasMessages"),
            state.get("captchaVisible"),
            state.get("error"),
        )
        return state


    async def _ensure_hidden_fields(self, page: Page) -> None:
        self.logger.debug("[supercias_pw:form] Rellenando campos ocultos...")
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

    async def _safe_text(self, page: Page, selector: str) -> str:
        try:
            t = await page.text_content(selector)
            return (t or "").strip()
        except Exception:
            return ""

    async def _value_or_text(self, page: Page, selector: str) -> str:
        self.logger.debug("[supercias_pw:value] Extrayendo selector=%s", selector)
        try:
            if selector.endswith("/text()") or selector.endswith("/@value"):
                result = await page.evaluate(
                    "(xp) => { try { const r=document.evaluate(xp, document, null, XPathResult.STRING_TYPE, null); return r.stringValue || ''; } catch(e){ return ''; } }",
                    selector,
                )
                return (result or "").strip()
            el = await page.query_selector(selector)
            if not el:
                self.logger.debug(
                    "[supercias_pw:value] No encontrado selector=%s", selector
                )
                return ""
            try:
                v = await el.input_value()
                if v:
                    self.logger.debug(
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
                    self.logger.debug(
                        "[supercias_pw:value] attr value selector=%s len=%s",
                        selector,
                        len(v),
                    )
                    return v.strip()
            except Exception:
                pass
            t = await el.text_content()
            if t:
                self.logger.debug(
                    "[supercias_pw:value] text_content selector=%s len=%s",
                    selector,
                    len(t),
                )
            return (t or "").strip()
        except Exception:
            self.logger.debug(
                "[supercias_pw:value] Error extrayendo selector=%s", selector
            )
            return ""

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

    async def _first_handle(self, page: Page, xpath: str):
        self.logger.debug(
            "[supercias_pw:handle] Buscando primer handle xpath=%s", xpath
        )
        loc = page.locator(xpath)
        await loc.first.wait_for(state="attached", timeout=15000)
        return await loc.first.element_handle()

    async def _get_input_from_label_for(
        self, page: Page, label_text: str
    ) -> Optional[Any]:
        self.logger.debug("[supercias_pw:form] Buscando input for label=%s", label_text)
        label = page.locator(
            f"//label[normalize-space()={json.dumps(label_text)}]"
        ).first
        await label.wait_for(state="attached", timeout=10000)
        for_attr = await label.get_attribute("for")
        if not for_attr:
            self.logger.debug(
                "[supercias_pw:form] Label sin atributo 'for' label=%s", label_text
            )
            return None
        safe_for_attr = for_attr.replace(":", "\\:")
        return await page.query_selector(f"#{safe_for_attr}")

    async def _element_is_checked(self, el_handle) -> bool:
        if not el_handle:
            return False
        try:
            val = await el_handle.evaluate("el => !!el.checked")
            self.logger.debug("[supercias_pw:form] element_is_checked=%s", val)
            return val
        except Exception:
            return False

    async def _element_ready_like_ruc_input(self, el_handle) -> bool:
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
                self.logger.debug("[supercias_pw:form] RUC input heuristics OK")
            return ready
        except Exception:
            return False


__all__ = ["SuperciasPlaywrightScraper"]
