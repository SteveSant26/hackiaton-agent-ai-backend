from __future__ import annotations

import asyncio
from typing import Any, Dict, Optional

from application.mixins.logging_mixin import LoggingMixin
from domain.interfaces.company_scrapper import ICompanyDataSource

from infrastructure.scrappers import (
    SuperciasPlaywrightScraper,  # puede ser None si no hay playwright
    SRIHTTPClient,
)


class MultiSourceCompanyDataSource(ICompanyDataSource, LoggingMixin):  # type: ignore[misc]
    def __init__(
        self,
        supercias_scraper: Optional[SuperciasPlaywrightScraper] = None,
        sri_scraper: Optional[SRIHTTPClient] = None,
    ) -> None:
        super().__init__()
        # No instanciar de inmediato: hacerlo bajo demanda para reducir latencia
        self.supercias_scraper = supercias_scraper  # type: ignore
        self.sri_scraper = sri_scraper  # type: ignore

    def _ensure_supercias(self) -> Optional[SuperciasPlaywrightScraper]:  # type: ignore[name-defined]
        if self.supercias_scraper is None:
            try:
                if SuperciasPlaywrightScraper is not None:
                    self.supercias_scraper = SuperciasPlaywrightScraper()  # type: ignore[call-arg]
            except Exception as e:  # pragma: no cover
                self.logger.warning("[multi_ds] Supercias no disponible: %s", e)
                self.supercias_scraper = None  # explicit
        return self.supercias_scraper

    def _ensure_sri(self) -> Optional[SRIHTTPClient]:  # type: ignore[name-defined]
        if self.sri_scraper is None:
            try:
                self.sri_scraper = SRIHTTPClient()
            except Exception as e:  # pragma: no cover
                self.logger.warning("[multi_ds] SRI client no disponible: %s", e)
                self.sri_scraper = None
        return self.sri_scraper

    async def get_company_info_by_ruc(self, ruc: str) -> Dict[str, Any]:  # type: ignore[override]
        ruc = (ruc or "").strip()
        if not ruc:
            return {}
        self.logger.info("[multi_ds] consulta ruc=%s", ruc)
        supercias_data, sri_data = await self._fetch_sources(ruc)
        merged = self._merge_primary(supercias_data, sri_data)
        self._merge_timestamp(merged, supercias_data, sri_data)
        self._merge_additional(merged, supercias_data, sri_data)
        self._attach_errors(merged, supercias_data, sri_data)
        self._unify_aliases(merged)
        self._enrich_combined_fields(merged, supercias_data, sri_data)
        merged["_sources"] = self._sources_list(supercias_data, sri_data)
        merged.setdefault("tax_id", ruc)
        return merged

    # -------- Internal helpers (split para reducir complejidad) -------- #
    async def _fetch_sources(self, ruc: str) -> tuple[Dict[str, Any], Dict[str, Any]]:
        async def safe_call(fn):
            try:
                return await fn(ruc)
            except Exception as e:  # pragma: no cover
                return {"tax_id": ruc, "error": str(e)}

        # Lazy init de clientes
        sup = self._ensure_supercias()
        sri = self._ensure_sri()

        tasks = []
        if sup:
            tasks.append(safe_call(sup.get_company_info_by_ruc))
        else:
            tasks.append(asyncio.sleep(0, result={}))
        if sri:
            tasks.append(safe_call(sri.get_company_info_by_ruc))
        else:
            tasks.append(asyncio.sleep(0, result={}))
        res = await asyncio.gather(*tasks)  # type: ignore
        return res[0], res[1]

    def _merge_primary(
        self, sup: Dict[str, Any], sri: Dict[str, Any]
    ) -> Dict[str, Any]:
        merged: Dict[str, Any] = {}
        for src in (sup, sri):
            for k, v in src.items():
                if k.startswith("_") or k in {"additional", "error"}:
                    continue
                if k not in merged or merged.get(k) in (None, ""):
                    merged[k] = v
        return merged

    def _merge_timestamp(
        self, merged: Dict[str, Any], sup: Dict[str, Any], sri: Dict[str, Any]
    ) -> None:
        for src in (sri, sup):  # prefer SRI
            ts = src.get("_fetched_at") or src.get("fetched_at")
            if ts:
                merged["_fetched_at"] = ts
                break

    def _merge_additional(
        self, merged: Dict[str, Any], sup: Dict[str, Any], sri: Dict[str, Any]
    ) -> None:
        additional: Dict[str, Any] = {}
        sup_add = sup.get("additional")
        if isinstance(sup_add, dict):
            additional.update(sup_add)
        # Raw leftovers (keys not already merged) for traceability
        sri_block = {
            k: v
            for k, v in sri.items()
            if k not in merged
            and not k.startswith("_")
            and k not in {"additional", "error"}
        }
        sup_block_raw = {
            k: v
            for k, v in sup.items()
            if k not in merged
            and not k.startswith("_")
            and k not in {"additional", "error"}
        }
        if sri_block:
            additional["sri_data"] = sri_block
        if sup_block_raw:
            additional["supercias_data_raw"] = sup_block_raw
        if additional:
            merged["additional"] = additional

    def _attach_errors(
        self, merged: Dict[str, Any], sup: Dict[str, Any], sri: Dict[str, Any]
    ) -> None:
        if sup.get("error"):
            merged["error_supercias"] = sup.get("error")
        if sri.get("error"):
            merged["error_sri"] = sri.get("error")
        if merged.get("error_supercias") and merged.get("error_sri"):
            merged["error"] = "all_sources_failed"

    def _unify_aliases(self, merged: Dict[str, Any]) -> None:
        """Aplica alias para nombres, fechas y estado legal reduciendo duplicados."""
        self._apply_name_aliases(merged)
        self._apply_date_aliases(merged)
        self._apply_status_aliases(merged)
        # Eliminar claves alias residuales
        for alias_key in (
            "business_name_alias",
            "incorporation_date_alias",
            "legal_status_alias",
        ):
            merged.pop(alias_key, None)

    def _apply_name_aliases(self, merged: Dict[str, Any]) -> None:
        if not merged.get("business_name"):
            bn_alias = merged.get("business_name_alias") or merged.get("legal_name")
            if bn_alias:
                merged["business_name"] = bn_alias
        if not merged.get("legal_name") and merged.get("business_name"):
            merged["legal_name"] = merged.get("business_name")

    def _apply_date_aliases(self, merged: Dict[str, Any]) -> None:
        if not merged.get("incorporation_date"):
            inc_alias = merged.get("incorporation_date_alias") or merged.get(
                "start_date"
            )
            if inc_alias:
                merged["incorporation_date"] = inc_alias

    def _apply_status_aliases(self, merged: Dict[str, Any]) -> None:
        if not merged.get("legal_status"):
            ls_alias = merged.get("legal_status_alias") or merged.get("status")
            if ls_alias:
                merged["legal_status"] = ls_alias

    def _sources_list(self, sup: Dict[str, Any], sri: Dict[str, Any]) -> list[str]:
        sources: list[str] = []
        if sup:
            sources.append("supercias")
        if sri:
            sources.append("sri")
        return sources

    def _enrich_combined_fields(
        self, merged: Dict[str, Any], sup: Dict[str, Any], sri: Dict[str, Any]
    ) -> None:
        """Crea campos compuestos unificados (representatives, activities, compliance)."""
        # Representatives
        reps_list: list[Any] = []
        lr = merged.get("legal_representatives")
        if isinstance(lr, list):
            reps_list.extend(lr)
        rep_single = merged.get("representative")
        if rep_single and rep_single not in reps_list:
            reps_list.append(rep_single)
        if reps_list:
            merged["representatives"] = reps_list
            if not merged.get("representative"):
                merged["representative"] = (
                    reps_list[0] if isinstance(reps_list[0], str) else str(reps_list[0])
                )
        # Activities list (ciiu code + main_activity description)
        activities = []
        if merged.get("ciiu"):
            activities.append({"type": "ciiu", "value": merged.get("ciiu")})
        if merged.get("main_activity"):
            activities.append({"type": "main", "value": merged.get("main_activity")})
        if activities:
            merged["activities"] = activities
        # Compliance grouping
        compliance_keys = [
            "must_keep_accounting",
            "withholding_agent",
            "special_taxpayer",
            "ghost_taxpayer",
            "non_existent_transactions",
        ]
        compliance = {k: merged.get(k) for k in compliance_keys if k in merged}
        if compliance:
            merged["compliance"] = compliance


def build_multi_source_company_data_source() -> MultiSourceCompanyDataSource:
    """Factory que siempre intenta habilitar Supercias.

    No usa ninguna variable de entorno para deshabilitarla. Si Playwright o el
    scraper no están disponibles, cae automáticamente a SRI y registra un aviso.
    """
    return MultiSourceCompanyDataSource()


__all__ = ["MultiSourceCompanyDataSource", "build_multi_source_company_data_source"]
