from __future__ import annotations

from application.use_cases.base_use_case import BaseUseCase
from domain.repositories.credit_application_repository import (
    ICreditApplicationRepository,
)
from domain.repositories.financial_statement_repository import (
    IFinancialStatementRepository,
)
from domain.repositories.score_repository import IScoreRepository
from domain.repositories.company_repository import ICompanyRepository
from domain.entities.alt_risk_score import AltRiskScoreEntity, DriverContribution
from domain.interfaces.social_scraper import ISocialScraper, SocialSnapshot
from domain.interfaces.nlp_service import INLPService
from application.use_cases.build_feature_vector import BuildFeatureVectorUseCase
from application.use_cases.compute_alt_score import ComputeAltScoreUseCase
from application.use_cases.run_social_scraping import RunSocialScrapingUseCase
from application.use_cases.run_nlp_extraction import RunNLPExtractionUseCase
import uuid
from domain.exceptions.base import ResourceNotFoundError
import logging


class ProcessCreditApplicationUseCase(BaseUseCase[str, dict]):
    def __init__(
        self,
        credit_repo: ICreditApplicationRepository,
        fin_repo: IFinancialStatementRepository,
        score_repo: IScoreRepository,
        company_repo: ICompanyRepository,
        scraper: ISocialScraper,
        nlp: INLPService,
        build_vector_uc: BuildFeatureVectorUseCase,
        compute_score_uc: ComputeAltScoreUseCase,
        social_scrape_uc: RunSocialScrapingUseCase | None = None,
        nlp_uc: RunNLPExtractionUseCase | None = None,
    ):
        """Orquesta el pipeline usando casos modulares.

        Mantiene compatibilidad con flujos existentes; ingestión financiera se asume realizada previamente.
        """
        super().__init__()
        self.credit_repo = credit_repo
        self.fin_repo = fin_repo
        self.score_repo = score_repo
        self.company_repo = company_repo
        self.scraper = scraper
        self.nlp = nlp
        self.build_vector_uc = build_vector_uc
        self.compute_score_uc = compute_score_uc
        self.social_scrape_uc = social_scrape_uc or RunSocialScrapingUseCase(scraper)
        self.nlp_uc = nlp_uc or RunNLPExtractionUseCase(nlp)

    async def _get_reputation(self, handle: str | None) -> dict | None:
        if not handle:
            return None
        snapshot: SocialSnapshot = await self.social_scrape_uc.execute(handle)
        nlp_payload = await self.nlp_uc.execute(
            {
                "texts": snapshot.get("review_texts", []),
            }
        )
        return {
            "reputation_score": nlp_payload.get("sentiment_norm", 0.0),
            "review_count_norm": snapshot.get("review_count_norm", 0.0),
        }

    @staticmethod
    def _label_from_score(
        score: float,
        *,
        high: float = 0.80,
        mid: float = 0.60,
        high_label: str = "Alta",
        mid_label: str = "Moderada",
        low_label: str = "Baja",
    ) -> str:
        if score >= high:
            return high_label
        if score >= mid:
            return mid_label
        return low_label

    async def execute(self, application_id: str) -> dict:
        app = await self.credit_repo.get_by_id(application_id)
        if not app:
            raise ResourceNotFoundError("Aplicación no encontrada")
        # 1. Obtener últimos estados financieros (pre-ingestión ya sucedió)
        financials = await self.fin_repo.get_latest(app.tax_id, limit=1)
        fin_dicts = [f.model_dump() for f in financials]

        # 2. Reputación digital (scraping + NLP)
        handle = getattr(app, "social_handle", None)
        reputation = await self._get_reputation(handle)

        # 3. Construir vector de características
        fv_data = await self.build_vector_uc.execute(
            {
                "financials": fin_dicts,
                "reputation": reputation,
                "references": None,
                "behavior": None,
            }
        )
        filled = fv_data["filled"]
        missing = fv_data["missing"]

        # 4. Calcular score
        score_data = await self.compute_score_uc.execute(filled)
        entity = AltRiskScoreEntity(
            id=str(uuid.uuid4()),
            tax_id=app.tax_id,
            application_id=app.id,
            score=score_data["score"],
            risk_class=score_data["risk_class"],
            recommended_credit_limit=score_data["recommended_credit_limit"],
            dimension_breakdown=score_data["dimension_breakdown"],
            driver_contributions=[
                DriverContribution(
                    name=d["dimension"], contribution=d["weighted_contribution"]
                )
                for d in score_data["drivers"]
            ],
            missing_variables=missing,
        )
        await self.score_repo.save(entity)

        # 5. Actualizar compañía con scores y reputación social (si aplica)
        try:
            company = await self.company_repo.get_by_id(app.tax_id)
            if company:
                company.risk_score = float(score_data["score"])
                company.risk_level = score_data["risk_class"]
                # Confianza: reutilizamos el mismo score por ahora y etiquetamos
                company.confidence_score = float(score_data["score"])
                conf_score = float(company.confidence_score or 0.0)
                company.confidence_level = self._label_from_score(conf_score)
                if reputation and isinstance(
                    reputation.get("reputation_score"), (int, float)
                ):
                    rep_score = float(reputation["reputation_score"])  # type: ignore[index]
                    company.social_reputation_score = rep_score
                    company.social_reputation_label = self._label_from_score(
                        rep_score,
                        high_label="Alta",
                        mid_label="Media",
                        low_label="Baja",
                    )
                await self.company_repo.update(app.tax_id, company)
        except Exception:
            # No bloquea el flujo si falla actualización de compañía
            logging.getLogger(__name__).exception(
                "[credit_app] Falló actualización de compañía",
                extra={"tax_id": app.tax_id},
            )
        return {
            "application_id": app.id,
            "tax_id": app.tax_id,
            "score": score_data,
            "missing": missing,
        }
