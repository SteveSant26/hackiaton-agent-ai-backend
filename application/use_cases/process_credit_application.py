from __future__ import annotations
"""Pipeline completo para procesar una solicitud de crédito alternativa."""
from application.use_cases.base_use_case import BaseUseCase
from domain.repositories.credit_application_repository import ICreditApplicationRepository
from domain.repositories.financial_statement_repository import IFinancialStatementRepository
from domain.repositories.score_repository import IScoreRepository
from domain.entities.alt_risk_score import AltRiskScoreEntity, DriverContribution
from domain.interfaces.scoring_service import IScoringService
from domain.interfaces.feature_engineering_service import IFeatureEngineeringService
from domain.interfaces.social_scraper import ISocialScraper, SocialSnapshot
from domain.interfaces.nlp_service import INLPService
import uuid
from domain.exceptions.base import ResourceNotFoundError

class ProcessCreditApplicationUseCase(BaseUseCase[str, dict]):
    def __init__(
        self,
        credit_repo: ICreditApplicationRepository,
        fin_repo: IFinancialStatementRepository,
        score_repo: IScoreRepository,
        scoring: IScoringService,
        fe: IFeatureEngineeringService,
        scraper: ISocialScraper,
        nlp: INLPService,
    ):
        super().__init__()
        self.credit_repo = credit_repo
        self.fin_repo = fin_repo
        self.score_repo = score_repo
        self.scoring = scoring
        self.fe = fe
        self.scraper = scraper
        self.nlp = nlp

    async def execute(self, application_id: str) -> dict:
        app = await self.credit_repo.get_by_id(application_id)
        if not app:
            raise ResourceNotFoundError("Aplicación no encontrada")
        financials = await self.fin_repo.get_latest(app.tax_id, limit=1)
        fin_dicts = [f.model_dump() for f in financials]
        reputation = None
        handle = getattr(app, "social_handle", None)
        if handle:
            snapshot: SocialSnapshot = await self.scraper.fetch(handle)
            texts = snapshot.get("review_texts", [])
            nlp_res = await self.nlp.sentiment_and_topics(texts)
            reputation = {
                "reputation_score": self.nlp.normalize_sentiment(nlp_res.get("sentiment", 0.0)),
                "post_frequency_norm": snapshot.get("post_frequency_norm", 0.0),
                "review_count_norm": snapshot.get("review_count_norm", 0.0),
            }
        feature_vector_result = self.fe.build_feature_vector(
            financials=fin_dicts, reputation=reputation, references=None, behavior=None
        )
        feature_vector_result.setdefault(
            "scenario_income_plus_10", feature_vector_result.get("cash_flow_stability", 0.5)
        )
        feature_vector_result.setdefault(
            "scenario_reputation_improved", feature_vector_result.get("reputation_score", 0.5)
        )
        filled, missing = self.fe.apply_imputation(feature_vector_result)
        score_data = self.scoring.score(filled)
        entity = AltRiskScoreEntity(
            id=str(uuid.uuid4()),
            tax_id=app.tax_id,
            application_id=app.id,
            score=score_data["score"],
            risk_class=score_data["risk_class"],
            recommended_credit_limit=score_data["recommended_credit_limit"],
            dimension_breakdown=score_data["dimension_breakdown"],
            driver_contributions=[
                DriverContribution(name=d["dimension"], contribution=d["weighted_contribution"]) for d in score_data["drivers"]
            ],
            missing_variables=missing,
        )
        await self.score_repo.save(entity)
        return {
            "application_id": app.id,
            "tax_id": app.tax_id,
            "score": score_data,
            "missing": missing,
        }
