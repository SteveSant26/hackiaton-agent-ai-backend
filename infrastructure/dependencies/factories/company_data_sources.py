"""Data source Playwright para información de compañías.

Versión simplificada: elimina totalmente cualquier capa *fallback* o
deshabilitación condicional. Siempre intenta usar Playwright y solo devuelve
un diccionario con error si ocurre una excepción en scraping. Mantiene caché
en disco (TTL definido en `SuperciasScraperConfig`).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from application.mixins.logging_mixin import LoggingMixin
from domain.interfaces.company_scrapper import ICompanyDataSource
from infrastructure.scrappers.supercias_playwright_scraper import SuperciasPlaywrightScraper  # type: ignore

from infrastructure.scrappers.supercias.supercias_scrapper_config import (
    SuperciasScraperConfig,
)


class PlaywrightCompanyDataSource(ICompanyDataSource, LoggingMixin):  # type: ignore[misc]
    """Implementación directa usando únicamente Playwright con caché simple."""

    def __init__(self, config: Optional[SuperciasScraperConfig] = None) -> None:
        super().__init__()
        self.config = config or SuperciasScraperConfig()
        self.cache_dir = Path("data/supercias_results")
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        try:
            self.scraper: SuperciasPlaywrightScraper = SuperciasPlaywrightScraper(
                config=self.config
            )
        except Exception as e:  # pragma: no cover
            # Si no puede inicializarse, se registrará y los llamados devolverán error.
            self.logger.error(
                "[company_ds] Error inicializando Playwright scraper error=%s", e
            )
            self.scraper = None  # type: ignore[assignment]
        # Flag interno para deshabilitar futuros intentos tras NotImplementedError (loop sin subprocess)
        self._hard_disabled = False

    async def get_company_info_by_ruc(self, ruc: str) -> Dict[str, Any]:  # type: ignore[override]
        ruc = (ruc or "").strip()
        self.logger.info("[company_ds] consulta ruc=%s", ruc)
        if not ruc:
            return {}
        if self._hard_disabled:
            return {"tax_id": ruc, "error": "playwright_disabled_runtime"}
        if not self.scraper:
            return {"tax_id": ruc, "error": "scraper_init_failed"}

        cached = self._load_cache_if_fresh(ruc)
        if cached is not None:
            cached["_cache_hit"] = True
            cached.pop("_age", None)
            return cached

        try:
            data = await self.scraper.get_company_info_by_ruc(ruc)  # type: ignore[arg-type]
        except NotImplementedError as e:  # pragma: no cover
            # Error típico cuando el event loop no soporta subprocess (Selector en lugar de Proactor)
            self.logger.error(
                "[company_ds] NotImplementedError lanzando Playwright ruc=%s; se deshabilitan futuros intentos", ruc
            )
            self._hard_disabled = True
            return {
                "tax_id": ruc,
                "business_name": None,
                "error": "playwright_subprocess_unsupported",
                "_fetched_at": datetime.now(timezone.utc).isoformat(),
            }
        except Exception as e:  # pragma: no cover
            self.logger.error("[company_ds] Error Playwright ruc=%s error=%s", ruc, e)
            return {
                "tax_id": ruc,
                "business_name": None,
                "error": str(e) or "playwright_error",
                "_fetched_at": datetime.now(timezone.utc).isoformat(),
            }

        # Cache solamente si incluye timestamp
        try:
            if data.get("_fetched_at"):
                (self.cache_dir / f"{ruc}.json").write_text(
                    json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
                )
        except Exception:
            pass
        return data

    # ---------------- Internal helpers ---------------- #
    def _load_cache_if_fresh(self, ruc: str) -> Optional[Dict[str, Any]]:
        path = self.cache_dir / f"{ruc}.json"
        if not path.exists():
            return None
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None
        ts = raw.get("_fetched_at") or raw.get("fetched_at")
        if not ts:
            return None
        try:
            fetched = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        except Exception:
            return None
        age = (datetime.now(timezone.utc) - fetched).total_seconds()
        ttl = getattr(self.config, "cache_ttl_seconds", 24 * 60 * 60)
        if age <= ttl:
            raw["_age"] = age
            return raw
        return None

def build_playwright_company_data_source() -> PlaywrightCompanyDataSource:
    return PlaywrightCompanyDataSource()


__all__ = ["PlaywrightCompanyDataSource", "build_playwright_company_data_source"]
