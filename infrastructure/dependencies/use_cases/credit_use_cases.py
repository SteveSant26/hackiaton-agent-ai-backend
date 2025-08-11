from __future__ import annotations
from application.use_cases.submit_credit_application import SubmitCreditApplicationUseCase
from application.use_cases.compute_alt_score import ComputeAltScoreUseCase
from application.use_cases.simulate_scenario import SimulateScenarioUseCase
from application.use_cases.process_credit_application import ProcessCreditApplicationUseCase
from application.services.feature_engineering_service import FeatureEngineeringService
from infrastructure.dependencies.services.scoring_services import get_alt_scoring_service
from infrastructure.dependencies.services.nlp_and_scraper_services import (
    get_social_scraper,
    get_nlp_service,
)
from infrastructure.db.repositories.credit_application_repository import BeanieCreditApplicationRepository
from infrastructure.db.repositories.financial_statement_repository import BeanieFinancialStatementRepository
from infrastructure.db.repositories.alt_risk_score_repository import BeanieAltRiskScoreRepository


def get_submit_credit_application_use_case() -> SubmitCreditApplicationUseCase:
    return SubmitCreditApplicationUseCase(BeanieCreditApplicationRepository())

def get_compute_alt_score_use_case() -> ComputeAltScoreUseCase:
    return ComputeAltScoreUseCase(get_alt_scoring_service())

def get_simulate_scenario_use_case() -> SimulateScenarioUseCase:
    return SimulateScenarioUseCase(get_alt_scoring_service())

def get_process_credit_application_use_case() -> ProcessCreditApplicationUseCase:
    return ProcessCreditApplicationUseCase(
        BeanieCreditApplicationRepository(),
        BeanieFinancialStatementRepository(),
        BeanieAltRiskScoreRepository(),
        get_alt_scoring_service(),
        FeatureEngineeringService(),
        get_social_scraper(),
        get_nlp_service(),
    )

__all__ = [
    "get_submit_credit_application_use_case",
    "get_compute_alt_score_use_case",
    "get_simulate_scenario_use_case",
    "get_process_credit_application_use_case",
]
