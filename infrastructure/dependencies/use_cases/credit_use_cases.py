from __future__ import annotations
from application.use_cases.submit_credit_application import (
    SubmitCreditApplicationUseCase,
)
from application.use_cases.compute_alt_score import ComputeAltScoreUseCase
from application.use_cases.simulate_scenario import SimulateScenarioUseCase
from application.use_cases.process_credit_application import (
    ProcessCreditApplicationUseCase,
)
from application.use_cases.build_feature_vector import BuildFeatureVectorUseCase
from application.use_cases.run_social_scraping import RunSocialScrapingUseCase
from application.use_cases.run_nlp_extraction import RunNLPExtractionUseCase
from application.use_cases.ingest_financials import IngestFinancialsUseCase
from application.services.feature_engineering_service import FeatureEngineeringService
from infrastructure.dependencies.services.scoring_services import (
    get_alt_scoring_service,
)
from infrastructure.dependencies.services.nlp_and_scraper_services import (
    get_social_scraper,
    get_nlp_service,
)
from infrastructure.dependencies.repositories.database_repos import (
    get_credit_application_repository,
    get_financial_statement_repository,
    get_alt_risk_score_repository,
    get_company_repository,
)


def get_submit_credit_application_use_case() -> SubmitCreditApplicationUseCase:
    return SubmitCreditApplicationUseCase(get_credit_application_repository())


def get_compute_alt_score_use_case() -> ComputeAltScoreUseCase:
    return ComputeAltScoreUseCase(get_alt_scoring_service())


def get_simulate_scenario_use_case() -> SimulateScenarioUseCase:
    return SimulateScenarioUseCase(get_alt_scoring_service())


def get_build_feature_vector_use_case() -> BuildFeatureVectorUseCase:
    return BuildFeatureVectorUseCase(FeatureEngineeringService())


def get_run_social_scraping_use_case() -> RunSocialScrapingUseCase:
    return RunSocialScrapingUseCase(get_social_scraper())


def get_run_nlp_extraction_use_case() -> RunNLPExtractionUseCase:
    return RunNLPExtractionUseCase(get_nlp_service())


def get_ingest_financials_use_case() -> IngestFinancialsUseCase:
    return IngestFinancialsUseCase(get_financial_statement_repository())


def get_process_credit_application_use_case() -> ProcessCreditApplicationUseCase:
    return ProcessCreditApplicationUseCase(
        credit_repo=get_credit_application_repository(),
        fin_repo=get_financial_statement_repository(),
        score_repo=get_alt_risk_score_repository(),
    company_repo=get_company_repository(),
        scraper=get_social_scraper(),
        nlp=get_nlp_service(),
        build_vector_uc=get_build_feature_vector_use_case(),
        compute_score_uc=get_compute_alt_score_use_case(),
        social_scrape_uc=get_run_social_scraping_use_case(),
        nlp_uc=get_run_nlp_extraction_use_case(),
    )


__all__ = [
    "get_submit_credit_application_use_case",
    "get_compute_alt_score_use_case",
    "get_simulate_scenario_use_case",
    "get_process_credit_application_use_case",
    "get_build_feature_vector_use_case",
    "get_run_social_scraping_use_case",
    "get_run_nlp_extraction_use_case",
    "get_ingest_financials_use_case",
]
