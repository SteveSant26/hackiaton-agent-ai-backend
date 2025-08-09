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

from .supercias import (SUPERCIAS_SELECTORS, CaptchaSolver,
                        SuperciasScraperConfig, none_if_no_aplica,
                        normalize_date, yn_to_bool)


class SuperciasScraper(ICompanyDataSource, LoggingMixin):
    """Scraper especializado para obtener información de compañías desde Supercias."""

    BASE_URL = "https://appscvsgen.supercias.gob.ec/consultaCompanias/societario/busquedaCompanias.jsf"
    MAX_CAPTCHA_RETRIES = 2
    SELECTORS = SUPERCIAS_SELECTORS

    def __init__(self, config: Optional[SuperciasScraperConfig] = None, **overrides):
        """
        Inicializa el scraper usando SIEMPRE la configuración centralizada.

        Args:
            config: Objeto SuperciasScraperConfig opcional.
            **overrides: Campos a sobreescribir en config (e.g., headless=False, save_dir="...").
        """
        # Config por defecto si no viene una
        if config is None:
            config = SuperciasScraperConfig()

        # Aplicar overrides de forma segura
        for key, value in overrides.items():
            if hasattr(config, key):
                if key == "save_dir" and value is not None:
                    value = Path(value)
                setattr(config, key, value)

        self.config = config

        # Crear carpeta si está definida
        if self.config.save_dir:
            self.config.save_dir.mkdir(parents=True, exist_ok=True)

    # ---------------------------
    # API principal (Clean arch)
    # ---------------------------
    async def get_company_info_by_ruc(
        self, ruc: str, *, force_refresh: bool = False
    ) -> Dict[str, Any]:
        ruc = (ruc or "").strip()
        if not ruc:
            return {}

        # 1) Intentar leer del caché si aplica
        if not force_refresh:
            cached = self._load_cached_if_fresh(ruc)
            if cached is not None:
                cached["_cache_hit"] = True
                return cached

        # 2) Scrape normal
        async with self._browser_session() as (browser, page):
            try:
                await self._navigate_initial(page)
                await self._select_ruc_radio(page)
                await self._type_ruc_and_select_autocomplete(page, ruc)
                success = await self._solve_and_submit_with_retries(page)
                if not success:
                    raise PlaywrightTimeoutError(
                        "No se pudo pasar la verificación/captcha tras reintentos."
                    )

                await page.wait_for_url(
                    "**/informacionCompanias*.jsf",
                    timeout=self.config.navigation_timeout_ms,
                )
                data = await self._collect_company_data(page, ruc)

            except PlaywrightTimeoutError as e:
                self.logger.warning(f"Timeout obteniendo datos para RUC={ruc}: {e}")
                data = {"tax_id": ruc, "error": "timeout"}
            except Exception as e:
                self.logger.error(f"Error scraping RUC={ruc}: {e}")
                data = {"tax_id": ruc, "error": str(e)}

        # 3) Guardar caché si hay nombre (o si quieres, siempre)
        if self.config.save_dir and data:
            self._save_cache(ruc, data)

        return data

    # ---------------------------
    # Caché a disco con TTL
    # ---------------------------
    def _cache_path(self, ruc: str) -> Optional[Path]:
        if not self.config.save_dir:
            return None
        return self.config.save_dir / f"{ruc}.json"

    def _load_cached_if_fresh(self, ruc: str) -> Optional[Dict[str, Any]]:
        path = self._cache_path(ruc)
        if not path or not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None

        # si no hay timestamp, considera sin TTL (devuelve igual o invalida según prefieras)
        ts = data.get("_fetched_at") or data.get("fetched_at")
        if not ts:
            return None  # o: return data

        try:
            fetched = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        except Exception:
            return None

        age = (datetime.now(timezone.utc) - fetched).total_seconds()
        if age <= max(0, self.config.cache_ttl_seconds):
            return data
        return None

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
        except Exception as e:
            self.logger.debug(f"No se pudo guardar JSON para {ruc}: {e}")

    # ---------------------------
    # Context manager helpers
    # ---------------------------
    class _BrowserAsyncContext:
        """Internal async context manager for Playwright browser/page lifecycle."""

        def __init__(self, parent: "SuperciasScraper", launch_cb: Callable[[], Any]):
            self._parent = parent
            self._launch_cb = launch_cb
            self.browser: Browser | None = None
            self.page: Page | None = None

        async def __aenter__(self) -> Tuple[Browser, Page]:  # type: ignore
            self.browser, self.page = await self._launch_cb()
            # Defensa: asegurar no None
            assert self.browser is not None and self.page is not None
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

    def _browser_session(self) -> "SuperciasScraper._BrowserAsyncContext":
        return self._BrowserAsyncContext(self, self._launch_browser)

    async def _launch_browser(self):
        self._playwright = await async_playwright().start()
        browser = await self._playwright.chromium.launch(headless=self.config.headless)
        page = await browser.new_page()
        return browser, page

    async def _navigate_initial(self, page: Page) -> None:
        self.logger.info("Iniciando navegación a página principal Supercias...")
        await page.goto(self.BASE_URL, wait_until="domcontentloaded")
        self.logger.info("Página cargada (domcontentloaded).")

    def _yn_to_bool(self, v: str) -> Optional[bool]:  # backward compat
        return yn_to_bool(v)

    def _none_if_no_aplica(self, v: str) -> Optional[str]:  # backward compat
        return none_if_no_aplica(v)

    async def _collect_company_data(self, page: Page, ruc: str) -> Dict[str, Any]:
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
            await page.locator(s["representative_button"]).click()
            await page.locator(s["representative_name"]).first.wait_for(
                state="visible", timeout=10000
            )
            representative = await self._value_or_text(page, s["representative_name"])
        except Exception:
            pass

        additional = await self._get_aditional_data(page)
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

    async def _get_aditional_data(self, page):
        await self._ensure_additional_info_open(page)
        s = self.SELECTORS
        is_state_supplier_raw = await self._value_or_text(page, s["is_state_supplier"])
        offers_remittances_raw = await self._value_or_text(
            page, s["offers_remittances"]
        )
        sells_on_credit_raw = await self._value_or_text(page, s["sells_on_credit"])
        belongs_to_mv_raw = await self._value_or_text(page, s["belongs_to_mv"])
        is_public_interest_raw = await self._value_or_text(
            page, s["is_public_interest"]
        )
        is_bic_raw = await self._value_or_text(page, s["is_bic"])
        bic_since_year_raw = await self._value_or_text(page, s["bic_since_year"])
        bic_impact_areas_raw = await self._value_or_text(page, s["bic_impact_areas"])
        judicial_disposition = await self._value_or_text(
            page, s["judicial_disposition"]
        )
        last_corp_update_raw = await self._value_or_text(page, s["last_corp_update_at"])
        is_foreign_domiciled_raw = await self._value_or_text(
            page, s["is_foreign_domiciled"]
        )
        return {
            "is_state_supplier": yn_to_bool(is_state_supplier_raw),
            "offers_remittances": yn_to_bool(offers_remittances_raw),
            "sells_on_credit": yn_to_bool(sells_on_credit_raw),
            "belongs_to_mv": yn_to_bool(belongs_to_mv_raw),
            "is_public_interest": yn_to_bool(is_public_interest_raw),
            "is_bic": yn_to_bool(is_bic_raw),
            "bic_since_year": none_if_no_aplica(bic_since_year_raw),
            "bic_impact_areas": none_if_no_aplica(bic_impact_areas_raw),
            "judicial_disposition": judicial_disposition or None,
            "last_corp_update_at": last_corp_update_raw or None,
            "is_foreign_domiciled": yn_to_bool(is_foreign_domiciled_raw),
        }

    # ---------------------------
    # Helpers de interacción UI
    # ---------------------------
    async def _select_ruc_radio(self, page: Page) -> None:
        # Clic al label "R.U.C." (estable por texto)
        await page.locator(self.SELECTORS["ruc_label"]).click()

        # Resolver el input radio real usando @for del label
        radio = await self._get_input_from_label_for(page, "R.U.C.")
        if radio and not await self._element_is_checked(radio):
            try:
                await radio.click()
            except Exception:
                # fallback: click al label de nuevo
                await page.locator(self.SELECTORS["ruc_label"]).click()

        # Esperar a que quede marcado
        if radio:
            await page.wait_for_function(
                "el => !!el && el.checked === true", arg=radio, timeout=8000
            )

        # Esperar readiness del input de RUC usando XPath (sin ID fijo)
        await self._wait_ruc_input_ready(page)

    async def _wait_ruc_input_ready(self, page: Page) -> bool:
        try:
            el = await self._first_handle(page, self.SELECTORS["ruc_input"])
            # Espera a que placeholder o maxLength “parezcan correctos”
            for _ in range(24):  # ~12s a pasos de 500ms
                if await self._element_ready_like_ruc_input(el):
                    return True
                await page.wait_for_timeout(500)
            return False
        except PlaywrightTimeoutError:
            return False

    async def _type_ruc_and_select_autocomplete(self, page: Page, ruc: str) -> None:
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
        except PlaywrightTimeoutError:
            await ruc_input.press("Tab")

        # Confirma que “compañía seleccionada” tiene contenido (sin usar ID fijo)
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

    # ---------------------------
    # Submit con reintento captcha
    # ---------------------------
    async def _solve_and_submit_with_retries(self, page: Page) -> bool:
        # Esperar aparición inicial de captcha
        await page.wait_for_selector(self.SELECTORS["captcha_image"], timeout=10000)
        await page.wait_for_selector(self.SELECTORS["captcha_input"], timeout=10000)
        for attempt in range(1, self.MAX_CAPTCHA_RETRIES + 1):
            await self._ensure_hidden_fields(page)
            captcha_text = await self._handle_captcha(page)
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
        return False

    async def _click_consult_button(self, page: Page) -> None:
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
                "el => { el.scrollIntoView({block:'center'}); el.click(); }",
                el,
            )
        except Exception:
            try:
                await btn.click(force=True)
            except Exception as e:
                self.logger.warning(f"Fallo al intentar click del botón: {e}")

    async def _handle_processing_overlay(self, page: Page) -> None:
        overlay_selector = self.SELECTORS["overlay_mask"]
        try:
            overlay = page.locator(overlay_selector)
            await overlay.wait_for(state="visible", timeout=5000)
            try:
                await overlay.wait_for(state="detached", timeout=15000)
            except PlaywrightTimeoutError:
                pass
        except PlaywrightTimeoutError:
            pass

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
        except PlaywrightTimeoutError:
            pass

    async def _wait_submit_result_state(
        self, page: Page, timeout_ms: int = 20000
    ) -> Dict[str, Any]:
        """Devuelve estado después de click: ok (navegó) o hay mensaje/refresh captcha."""
        res = await page.wait_for_function(
            """
            () => {
                const ok = location.href.includes('informacionCompanias');
                const msg = document.querySelector("#frmBusquedaCompanias\\\\:msgBusquedaCompanias .ui-messages-error, #frmBusquedaCompanias\\\\:msgBusquedaCompanias .ui-messages-warn");
                const captcha = document.querySelector("#frmBusquedaCompanias\\\\:captchaImage");
                return { ok, hasMsg: !!msg, captchaSrc: captcha ? captcha.getAttribute('src') : null };
            }
            """,
            timeout=timeout_ms,
        )
        return await res.json_value()

    async def _ensure_hidden_fields(self, page: Page) -> None:
        # setea los hidden que PrimeFaces espera, sin CSS selectors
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

    # ---------------------------
    # Helpers de scraping
    # ---------------------------
    async def _safe_text(self, page: Page, selector: str) -> str:
        try:
            t = await page.text_content(selector)
            return (t or "").strip()
        except Exception:
            return ""

    async def _value_or_text(self, page: Page, selector: str) -> str:
        """Obtiene valor desde inputs/textarea (input_value o atributo value) y hace fallback a textContent."""
        try:
            # Si el selector apunta directamente a /text() o /@value usamos evaluate XPath manualmente
            if selector.endswith("/text()") or selector.endswith("/@value"):
                # Ejecutar un XPath evaluation en el navegador
                result = await page.evaluate(
                    "(xp) => { try { const r=document.evaluate(xp, document, null, XPathResult.STRING_TYPE, null); return r.stringValue || ''; } catch(e){ return ''; } }",
                    selector,
                )
                return (result or "").strip()

            el = await page.query_selector(selector)
            if not el:
                return ""
            # 1) input/textarea reales
            try:
                v = await el.input_value()
                if v:
                    return v.strip()
            except Exception:
                pass
            # 2) atributo 'value'
            try:
                v = await el.get_attribute("value")
                if v:
                    return v.strip()
            except Exception:
                pass
            # 3) último recurso: textContent
            t = await el.text_content()
            return (t or "").strip()
        except Exception:
            return ""

    # ---------------------------
    # Captcha (OCR)
    # ---------------------------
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
        # Click al tab "Información adicional"
        tab = page.get_by_role("tab", name=re.compile(r"Información\s+adicional", re.I))
        await tab.scroll_into_view_if_needed()
        await tab.click()

        # Obtener el id del panel desde aria-controls del tab
        panel_id = await tab.get_attribute("aria-controls")
        if not panel_id:
            # Fallback: intenta encontrar el panel siguiente al tab
            await page.wait_for_timeout(300)
            # Busca cualquier panel visible de acordeón cercano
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

        # Esperar a que el panel quede visible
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

    async def _first_handle(self, page: Page, xpath: str):
        loc = page.locator(xpath)
        await loc.first.wait_for(state="attached", timeout=15000)
        return await loc.first.element_handle()

    async def _get_input_from_label_for(
        self, page: Page, label_text: str
    ) -> Optional[Any]:
        """Devuelve el input asociado al <label> por su atributo @for (sin depender de IDs fijos)."""
        label = page.locator(
            f"//label[normalize-space()={json.dumps(label_text)}]"
        ).first
        await label.wait_for(state="attached", timeout=10000)
        for_attr = await label.get_attribute("for")
        if not for_attr:
            return None
        # Buscar por id=for_attr (esto sí es estable porque lo leemos del DOM actual)
        safe_for_attr = for_attr.replace(":", "\\:")
        return await page.query_selector(f"#{safe_for_attr}")

    async def _element_is_checked(self, el_handle) -> bool:
        if not el_handle:
            return False
        try:
            return await el_handle.evaluate("el => !!el.checked")
        except Exception:
            return False

    async def _element_ready_like_ruc_input(self, el_handle) -> bool:
        if not el_handle:
            return False
        try:
            return await el_handle.evaluate(
                """
                el => {
                  const ph = (el.placeholder || '').toUpperCase();
                  const placeholderOk = ph.includes('R.U.C');
                  const lengthOk = Number(el.maxLength || 0) >= 10;
                  return placeholderOk || lengthOk;
                }
            """
            )
        except Exception:
            return False
