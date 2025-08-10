"""HTTP-based scraper for Supercias using httpx + BeautifulSoup.

This complements (not replaces) the existing Playwright driven scraper found in
`supercias_playwright_scraper.py` (antes `supercias_scrapper.py`). The Playwright version is more resilient for dynamic
flows (captcha, JS rendered components). This lightweight variant attempts a
pure HTTP extraction first (faster, cheaper) and can gracefully fall back to
returning a minimal structure if the site flow changes or JS is required.

Clean Architecture: Implements ICompanyDataSource so it can be injected into
application layer use cases (e.g., GetCompanyByRucUseCase) without leaking
infrastructure concerns.
"""

from __future__ import annotations

import asyncio
import re
from datetime import datetime, timezone
from typing import Any, Dict, Optional

import httpx
from bs4 import BeautifulSoup  # type: ignore

from application.mixins.logging_mixin import LoggingMixin
from domain.interfaces.company_scrapper import ICompanyDataSource


RUC_REGEX = re.compile(r"^\d{13}$")


class SuperciasHttpScraper(ICompanyDataSource, LoggingMixin):
    """Best-effort HTML fetcher for Supercias.

    NOTE: The Supercias consulta UI is PrimeFaces/JSF and usually requires
    dynamic interaction plus captcha resolution. Therefore, this HTTP variant
    cannot fully emulate the browser workflow. Strategy:
      1. Try direct detail endpoints (some Supercias deployments expose a
         JSON or HTML detail page if the RUC is embedded in a predictable URL).
      2. Parse key fields with robust CSS/XPath fallbacks.
      3. If unavailable, return a minimal payload so the higher layers can
         decide to fallback to the Playwright scraper if desired.
    """

    # Hypothetical direct detail endpoint pattern (adjust if real pattern differs)
    DETAIL_URL_PATTERNS = [
        "https://appscvsgen.supercias.gob.ec/consultaCompanias/fichaGeneral?RUC={ruc}",
        # Add more patterns if discovered
    ]

    TIMEOUT = 20.0
    RETRIES = 2

    async def get_company_info_by_ruc(self, ruc: str) -> Dict[str, Any]:  # type: ignore[override]
        ruc = (ruc or "").strip()
        if not RUC_REGEX.match(ruc):
            return {"tax_id": ruc, "error": "invalid_ruc_format"}

        for attempt in range(1, self.RETRIES + 1):
            result = await self._try_fetch_company_info(ruc)
            if result is not None:
                return result
            await asyncio.sleep(0.8 * attempt)

        # Fallback minimal payload (higher layer may decide to invoke Playwright version)
        return {
            "tax_id": ruc,
            "business_name": None,
            "legal_status": None,
            "ciiu": None,
            "company_type": None,
            "incorporation_date": None,
            "address": None,
            "representative": None,
            "source_url": None,
            "additional": None,
            "_fetched_at": datetime.now(timezone.utc).isoformat(),
            "_http_only": True,
        }

    async def _try_fetch_company_info(self, ruc: str) -> Optional[Dict[str, Any]]:
        for tpl in self.DETAIL_URL_PATTERNS:
            url = tpl.format(ruc=ruc)
            try:
                async with httpx.AsyncClient(
                    timeout=self.TIMEOUT, follow_redirects=True
                ) as client:
                    resp = await client.get(url, headers=self._headers())
                if resp.status_code != 200:
                    continue
                html = resp.text
                if not html or ("PrimeFaces" in html and "captcha" in html.lower()):
                    # Likely served the interactive page; cannot parse statically.
                    continue
                data = self._parse_html(html, ruc=ruc, source_url=str(resp.url))
                if data.get("business_name"):
                    return data
            except Exception as e:  # pragma: no cover - network variability
                self.logger.debug(f"Intento fallo URL {url}: {e}")
        return None

    # ---------------- Internal helpers ---------------- #
    def _headers(self) -> Dict[str, str]:
        return {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
            "Accept-Language": "es-EC,es;q=0.9,en;q=0.8",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Cache-Control": "no-cache",
        }

    def _parse_html(self, html: str, *, ruc: str, source_url: str) -> Dict[str, Any]:
        soup = BeautifulSoup(html, "html.parser")

        def txt(selector: str) -> Optional[str]:
            el = soup.select_one(selector)
            if not el:
                return None
            t = el.get_text(strip=True)
            return t or None

        # Heuristic selectors (adjust as real structure is confirmed)
        business_name = txt(
            ".razon-social, #razonSocial, th:contains('Razón Social') + td"
        )
        legal_status = txt(".estado, #estado, th:contains('Estado') + td")
        ciiu = txt(".ciiu, #ciiu, th:contains('CIUU'), th:contains('CIIU') + td")
        company_type = txt(".tipo-compania, #tipoCompania, th:contains('Tipo') + td")
        incorporation_date = txt(
            ".fecha-constitucion, #fechaConstitucion, th:contains('Constitución') + td"
        )
        address = txt(".direccion, #direccion, th:contains('Dirección') + td")
        representative = txt(
            ".representante, #representanteLegal, th:contains('Representante') + td"
        )

        return {
            "tax_id": ruc,
            "business_name": business_name,
            "legal_status": legal_status,
            "ciiu": ciiu,
            "company_type": company_type,
            "incorporation_date": incorporation_date,
            "address": address,
            "representative": representative,
            "source_url": source_url,
            "additional": None,  # HTTP variant does not traverse tabs
            "_fetched_at": datetime.now(timezone.utc).isoformat(),
        }


__all__ = ["SuperciasHttpScraper"]
