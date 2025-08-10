from fastapi import Depends

from application.mixins.dto_mapper_mixin import EntityToDTOMapper
from application.use_cases.company.get_companies_paginated import \
    GetCompaniesPaginatedUseCase
from application.use_cases.company.get_company_by_ruc import \
    GetCompanyByRucUseCase
from domain.repositories.company_repository import ICompanyRepository
from infrastructure.dependencies.mappers import get_company_mapper
from infrastructure.dependencies.repositories.database_repos import \
    get_company_repository
from infrastructure.scrappers.supercias_playwright_scraper import \
    SuperciasScraper
from infrastructure.scrappers.supercias_scraper import SuperciasHttpScraper


def get_companies_paginated_use_case(
    company_repo: ICompanyRepository = Depends(get_company_repository),
    company_mapper: EntityToDTOMapper = Depends(get_company_mapper),
) -> GetCompaniesPaginatedUseCase:
    return GetCompaniesPaginatedUseCase(company_repo, company_mapper)


def get_company_by_ruc_use_case(
    company_repo: ICompanyRepository = Depends(get_company_repository),
    company_mapper: EntityToDTOMapper = Depends(get_company_mapper),
) -> GetCompanyByRucUseCase:
    """Devuelve un use case con data_source que hace fallback.

    Estrategia:
    1. Verifica si ya existe archivo cache en data/supercias_results/<ruc>.json y si es fresco
       (esto lo maneja internamente SuperciasScraper cuando se usa Playwright, pero aquí
       hacemos un short‑circuit si existe para evitar lanzar navegador).
    2. Intenta HTTP rápido (SuperciasHttpScraper).
       - Si retorna payload con business_name (éxito) lo usamos.
       - Si retorna sólo estructura mínima (sin business_name) o error -> fallback a Playwright.
    3. Playwright (SuperciasScraper) hace scraping robusto + cachea.

    Se implementa envolviendo ambos scrapers en un adaptador simple que cumple ICompanyDataSource.
    """
    http_scraper = SuperciasHttpScraper()
    playwright_scraper = SuperciasScraper()  # usa cache interna data/supercias_results

    import json
    from datetime import datetime, timezone
    from pathlib import Path

    from domain.interfaces.company_scrapper import ICompanyDataSource

    class FallbackCompanyDataSource(ICompanyDataSource):  # type: ignore
        CACHE_DIR = Path("data/supercias_results")

        async def get_company_info_by_ruc(self, ruc: str):  # type: ignore[override]
            ruc = (ruc or "").strip()
            if not ruc:
                return {}
            # 1) Short-circuit cache file (si existe y no está vencido según ttl de SuperciasScraperConfig)
            cache_file = self.CACHE_DIR / f"{ruc}.json"
            if cache_file.exists():
                try:
                    raw = json.loads(cache_file.read_text(encoding="utf-8"))
                    ts = raw.get("_fetched_at") or raw.get("fetched_at")
                    if ts:
                        fetched = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                        age = (datetime.now(timezone.utc) - fetched).total_seconds()
                        # TTL = 24h por config default
                        if age <= 24 * 60 * 60:
                            raw["_cache_hit"] = True
                            return raw
                except Exception:
                    pass
            # 2) HTTP rápido
            try:
                http_data = await http_scraper.get_company_info_by_ruc(ruc)
            except Exception:
                http_data = {"tax_id": ruc, "_http_error": True}
            # Éxito si tiene business_name y no marcó error
            if http_data.get("business_name"):
                return http_data
            # 3) Fallback Playwright
            try:
                return await playwright_scraper.get_company_info_by_ruc(ruc)
            except Exception as e:  # último recurso: devolvemos lo mejor que tengamos
                http_data.setdefault("error", str(e))
                return http_data

    fallback_ds = FallbackCompanyDataSource()
    return GetCompanyByRucUseCase(
        company_repo=company_repo,
        data_source=fallback_ds,
        company_mapper=company_mapper,
    )


__all__ = [
    "get_companies_paginated_use_case",
    "get_company_by_ruc_use_case",
]
