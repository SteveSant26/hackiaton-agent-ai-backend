import asyncio
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Any, Optional, Callable, Tuple

import pytesseract
from PIL import Image
from playwright.async_api import (
    async_playwright,
    TimeoutError as PlaywrightTimeoutError,
    Page,
    Browser,
)

from application.mixins.logging_mixin import LoggingMixin
from domain.interfaces.company_scrapper import ICompanyDataSource


@dataclass(slots=True)
class SuperciasScraperConfig:
    """Configuration container for SuperciasScraper.

    Adding this dataclass keeps constructor backward compatible while
    offering a single place to tweak behavior/timeouts later.
    """

    headless: bool = True
    save_dir: Optional[Path] = None
    # Future tunables
    navigation_timeout_ms: int = 20_000
    captcha_visible_timeout_ms: int = 10_000
    autocomplete_timeout_ms: int = 8_000
    ocr_whitelist: str = "0123456789"
    captcha_image_filename: str = "captcha.png"  # relative or inside save_dir


class SuperciasScraper(ICompanyDataSource, LoggingMixin):
    """Scraper especializado para obtener información de compañías desde Supercias.

    Mantiene la funcionalidad original pero organiza la lógica en métodos
    más pequeños y configurables. Los logs existentes se preservan y se
    añaden algunos adicionales para facilitar el diagnóstico.
    """

    BASE_URL = "https://appscvsgen.supercias.gob.ec/consultaCompanias/societario/busquedaCompanias.jsf"
    MAX_CAPTCHA_RETRIES = 2  # mantener comportamiento original

    # Selectores centralizados para fácil mantenimiento
    SELECTORS = {
        "ruc_label": "label[for='frmBusquedaCompanias\\:tipoBusqueda\\:1']",
        "ruc_radio": "#frmBusquedaCompanias\\:tipoBusqueda\\:1",
        "ruc_input": "input#frmBusquedaCompanias\\:parametroBusqueda_input",
        "autocomplete_panel": "#frmBusquedaCompanias\\:parametroBusqueda_panel",
        "company_selected_panel": "#frmBusquedaCompanias\\:panelCompaniaSeleccionada",
        "captcha_image": "#frmBusquedaCompanias\\:captchaImage",
        "captcha_input": "#frmBusquedaCompanias\\:captcha",
        "consult_buttons": "#frmBusquedaCompanias\\:btnConsultarCompanania, #frmBusquedaCompanias\\:btnConsultarCompania",
        "overlay_mask": "div[id$='_modal'].ui-widget-overlay.ui-dialog-mask",
        "messages": "#frmBusquedaCompanias\\:msgBusquedaCompanias .ui-messages-error, #frmBusquedaCompanias\\:msgBusquedaCompanias .ui-messages-warn",
        # Datos resultado
        "business_name": 'div[style*="font-size:20px"][style*="color:white"]',
        "legal_status": "textarea#frmInformacionCompanias\\:j_idt110\\:j_idt156",
        "ciiu": "textarea#frmInformacionCompanias\\:j_idt110\\:j_idt362",
        "company_type": "textarea#frmInformacionCompanias\\:j_idt110\\:j_idt151",
        "incorporation_date": "input#frmInformacionCompanias\\:j_idt110\\:j_idt131",
        # Selectores para construir la dirección completa
        "address_street": "input#frmInformacionCompanias\\:j_idt110\\:j_idt187",
        "address_number": "input#frmInformacionCompanias\\:j_idt110\\:j_idt192",
        "address_province": "input#frmInformacionCompanias\\:j_idt110\\:j_idt167",
        # Selector para el botón que muestra a los administradores
        "representative_button": "a#frmMenu\\:menuAdministradoresActuales",
        # Selector para el nombre del representante (SÓLO FUNCIONA DESPUÉS DEL CLIC)
        # Nota: Este selector es una suposición y debe ser verificado.
        # Busca en la tabla de administradores la primera fila (tr) y la cuarta columna (td).
        "representative_name": "#frmInformacionCompanias\\:tblAdministradoresActuales_data > tr:first-child > td:nth-child(4)",
        # Info adicional
        "is_state_supplier": "input#frmInformacionCompanias\\:j_idt110\\:j_idt296",
        "offers_remittances": "input#frmInformacionCompanias\\:j_idt110\\:j_idt301",
        "sells_on_credit": "input#frmInformacionCompanias\\:j_idt110\\:j_idt306",
        "belongs_to_mv": "input#frmInformacionCompanias\\:j_idt110\\:j_idt311",
        "is_public_interest": "input#frmInformacionCompanias\\:j_idt110\\:j_idt316",
        "is_bic": "input#frmInformacionCompanias\\:j_idt110\\:j_idt321",
        "bic_since_year": "input#frmInformacionCompanias\\:j_idt110\\:j_idt326",
        "bic_impact_areas": "input#frmInformacionCompanias\\:j_idt110\\:j_idt331",
        "judicial_disposition": "input#frmInformacionCompanias\\:j_idt110\\:j_idt336",
        "last_corp_update_at": "input#frmInformacionCompanias\\:j_idt110\\:j_idt341",
        "is_foreign_domiciled": "input#frmInformacionCompanias\\:j_idt110\\:j_idt346",
    }

    def __init__(
        self,
        save_dir: str | None = None,
        headless: bool = True,
        config: SuperciasScraperConfig | None = None,
    ):
        # Compatibilidad: permitir parámetros directos o config completa
        if config is None:
            config = SuperciasScraperConfig(
                headless=headless, save_dir=Path(save_dir) if save_dir else None
            )
        else:
            # si pasan save_dir/headless además de config, priorizar explícitos
            if save_dir is not None:
                config.save_dir = Path(save_dir)
            config.headless = headless if headless is not None else config.headless

        self.config = config
        self.save_dir = config.save_dir
        if self.save_dir:
            self.save_dir.mkdir(parents=True, exist_ok=True)
        self.headless = config.headless

    # ---------------------------
    # API principal (Clean arch)
    # ---------------------------
    async def get_company_info_by_ruc(self, ruc: str) -> Dict[str, Any]:
        """Punto de entrada: obtiene información básica de una compañía por RUC.

        Args:
            ruc: Identificador tributario.
        Returns:
            Diccionario con datos básicos o información de error.
        """
        ruc = (ruc or "").strip()
        if not ruc:
            return {}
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
                print(f"Datos obtenidos para RUC={ruc}: {data}")

            except PlaywrightTimeoutError as e:  # Specific timeout pathway
                self.logger.warning(f"Timeout obteniendo datos para RUC={ruc}: {e}")
                data = {"tax_id": ruc, "error": "timeout"}
            except Exception as e:  # Generic catch to keep contract stable
                self.logger.error(f"Error scraping RUC={ruc}: {e}")
                data = {"tax_id": ruc, "error": str(e)}

        # Guardado opcional del JSON
        if self.save_dir and data.get("business_name"):
            try:
                out_file = self.save_dir / f"{ruc}.json"
                out_file.write_text(
                    json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
                )
            except Exception as e:
                self.logger.debug(f"No se pudo guardar JSON para {ruc}: {e}")

        return data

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
        browser = await self._playwright.chromium.launch(headless=self.headless)
        page = await browser.new_page()
        return browser, page

    async def _navigate_initial(self, page: Page) -> None:
        self.logger.info("Iniciando navegación a página principal Supercias...")
        await page.goto(self.BASE_URL, wait_until="domcontentloaded")
        self.logger.info("Página cargada (domcontentloaded).")

    def _yn_to_bool(self, v: str) -> Optional[bool]:
        print(f"Convirtiendo '{v}' a booleano.")
        v = (v or "").strip().upper()
        print(f"Valor convertido: {v}")
        if v == "SI":
            return True
        if v == "NO":
            return False
        return None

    def _none_if_no_aplica(self, v: str) -> Optional[str]:
        v = (v or "").strip()
        return None if v.upper() == "NO APLICA" or v == "" else v

    async def _collect_company_data(self, page: Page, ruc: str) -> Dict[str, Any]:
        s = self.SELECTORS

        business_name = await self._value_or_text(page, s["business_name"])
        legal_status = await self._value_or_text(page, s["legal_status"])
        ciiu = await self._value_or_text(page, s["ciiu"])
        company_type = await self._value_or_text(page, s["company_type"])
        incorporation_date_raw = await self._value_or_text(
            page, s["incorporation_date"]
        )

        # Normaliza dd/mm/yyyy -> yyyy-mm-dd si aplica
        incorporation_date = incorporation_date_raw
        if incorporation_date_raw and "/" in incorporation_date_raw:
            parts = incorporation_date_raw.split("/")
            if len(parts) == 3 and all(parts):
                dd, mm, yyyy = parts
                if len(yyyy) == 4:
                    incorporation_date = f"{yyyy}-{mm.zfill(2)}-{dd.zfill(2)}"

        # Dirección desde inputs reales
        street = await self._value_or_text(page, s["address_street"])
        number = await self._value_or_text(page, s["address_number"])
        province = await self._value_or_text(page, s["address_province"])
        address_parts = [
            p.strip() for p in [street, number, province] if p and p.strip()
        ]
        address = ", ".join(address_parts)

        # Administradores
        representative = ""

        try:
            await page.click(s["representative_button"])
            await page.wait_for_selector(
                "#frmInformacionCompanias\\:tblAdministradoresActuales_data",
                state="visible",
                timeout=8000,
            )
            # Simple: primera fila, 4ta columna (ajusta si necesitas filtrar por cargo)
            representative = await self._value_or_text(page, s["representative_name"])
        except Exception:
            pass

        aditional_data = await self._get_aditional_data(page)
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
            **aditional_data,
        }

    async def _get_aditional_data(self, page):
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
            "is_state_supplier    ": self._yn_to_bool(is_state_supplier_raw),
            "offers_remittances   ": self._yn_to_bool(offers_remittances_raw),
            "sells_on_credit      ": self._yn_to_bool(sells_on_credit_raw),
            "belongs_to_mv        ": self._yn_to_bool(
                belongs_to_mv_raw
            ),  # mantén también el raw
            "is_public_interest   ": self._yn_to_bool(is_public_interest_raw),
            "is_bic               ": self._yn_to_bool(is_bic_raw),
            "bic_since_year       ": self._none_if_no_aplica(bic_since_year_raw),
            "bic_impact_areas     ": self._none_if_no_aplica(bic_impact_areas_raw),
            "judicial_disposition  ": judicial_disposition or None,
            "last_corp_update_at  ": last_corp_update_raw or None,
            "is_foreign_domiciled ": self._yn_to_bool(is_foreign_domiciled_raw),
        }

    # ---------------------------
    # Helpers de interacción UI
    # ---------------------------
    async def _select_ruc_radio(self, page: Page) -> None:
        label_selector = self.SELECTORS["ruc_label"]
        await page.wait_for_selector(label_selector, timeout=10000)
        label = page.locator(label_selector)
        await label.scroll_into_view_if_needed()
        await label.click()

        # Usar getElementById para evitar problemas de escape con ':' en querySelector
        await page.wait_for_function(
            "() => { const el = document.getElementById('frmBusquedaCompanias:tipoBusqueda:1'); return !!el && el.checked === true; }",
            timeout=8000,
        )

        await page.wait_for_function(
            """
            () => {
              const el = document.querySelector('input#frmBusquedaCompanias\\\\:parametroBusqueda_input');
              return el && (
                  (el.placeholder && el.placeholder.toUpperCase().includes('R.U.C')) ||
                  (Number(el.maxLength) >= 10)
              );
            }
        """,
            timeout=8000,
        )

    async def _type_ruc_and_select_autocomplete(self, page: Page, ruc: str) -> None:
        ruc_input_selector = self.SELECTORS["ruc_input"]
        panel_selector = self.SELECTORS["autocomplete_panel"]

        await page.wait_for_selector(ruc_input_selector, timeout=10000)
        ruc_input = page.locator(ruc_input_selector)
        await ruc_input.fill("")
        await ruc_input.type(ruc, delay=40)

        panel = page.locator(panel_selector)
        try:
            await panel.wait_for(state="visible", timeout=6000)
            first_item = panel.locator("li").first
            await first_item.click()
        except PlaywrightTimeoutError:
            await ruc_input.press("Tab")

        await page.wait_for_function(
            """
            () => {
              const el = document.querySelector('#frmBusquedaCompanias\\\\:panelCompaniaSeleccionada');
              return el && el.innerText.trim().length > 0;
            }
        """,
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
            await self._prepare_before_submit(page)
            captcha_text = await self._handle_captcha(page)
            if not captcha_text:
                self.logger.info("Captcha vacío; no se enviará este intento.")
                continue

            await self._fill_captcha(page, captcha_text)
            await self._dispatch_captcha_events(page)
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

    async def _prepare_before_submit(self, page: Page) -> None:
        await self._ensure_hidden_fields(page)

    async def _dispatch_captcha_events(self, page: Page) -> None:
        sel = self.SELECTORS["captcha_input"]
        for ev in ("input", "change", "blur"):
            try:
                await page.dispatch_event(sel, ev)
            except Exception:
                pass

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
            t = await page.text_content(selector)
            return (t or "").strip()
        except Exception:
            return ""

    # ---------------------------
    # Captcha (OCR)
    # ---------------------------
    async def _handle_captcha(self, page: Page) -> str:
        self.logger.info("Esperando imagen de captcha...")
        captcha_selector = self.SELECTORS["captcha_image"]

        try:
            await page.wait_for_selector(captcha_selector, timeout=10000)
            captcha_element = await page.query_selector(captcha_selector)
        except PlaywrightTimeoutError:
            self.logger.warning("Captcha no apareció dentro del timeout.")
            return ""

        if not captcha_element:
            self.logger.warning("No se encontró el elemento de captcha.")
            return ""

        captcha_text: str = ""
        try:
            # Determinar ruta de guardado (opcional) sin cambiar comportamiento base
            file_name = self.config.captcha_image_filename
            if self.save_dir:
                file_path = self.save_dir / file_name
            else:
                file_path = Path(file_name)

            await captcha_element.screenshot(path=str(file_path))
            self.logger.info(f"Captcha guardado como {file_path}")

            captcha_image = Image.open(file_path)
            ocr_config = (
                f"--psm 7 -c tessedit_char_whitelist={self.config.ocr_whitelist}"
            )
            captcha_text = pytesseract.image_to_string(
                captcha_image,
                config=ocr_config,
            ).strip()
            # Limpieza adicional (solo dígitos, mantener longitud original si aplica)
            cleaned = re.sub(rf"[^{self.config.ocr_whitelist}]", "", captcha_text)
            if cleaned != captcha_text:
                self.logger.info(
                    f"Captcha OCR limpiado: '{captcha_text}' -> '{cleaned}'"
                )
            captcha_text = cleaned
            self.logger.info(f"Captcha OCR (final): '{captcha_text}'")
        except Exception as e:
            self.logger.error(f"Error procesando captcha: {e}")
            captcha_text = ""

        return captcha_text

    async def _fill_captcha(self, page: Page, captcha_text: str) -> None:
        selector = self.SELECTORS["captcha_input"]
        try:
            await page.fill(selector, captcha_text)
            self.logger.info(
                f"Captcha rellenado: '{captcha_text}' == {await page.locator(selector).input_value()}"
            )
        except Exception as e:
            self.logger.warning(f"No se pudo rellenar el captcha: {e}")
