from fastapi import Depends

from application.use_cases.agent import (
    ClearAgentSessionUseCase,
    DeleteAgentSessionUseCase,
    ListAgentMessagesUseCase,
    ListAgentSessionsUseCase,
    SendAgentMessageUseCase,
    UpdateAgentSessionUseCase,
)
from application.use_cases.agent.analyze_session_companies import (
    AnalyzeSessionCompaniesUseCase,
)
from application.use_cases.get_dashboard_data import GetDashboardDataUseCase
from application.use_cases.company.get_company_by_ruc import GetCompanyByRucUseCase
from domain.repositories.agent_repository import IAgentRepository
from infrastructure.dependencies.repositories.agent_repos import get_agent_repository
from infrastructure.db.repositories.file_repository_impl import FileRepositoryImpl
from infrastructure.dependencies.use_cases.company_use_cases import (
    get_company_by_ruc_use_case,
    get_update_company_by_ruc_use_case,
)
from infrastructure.dependencies.use_cases.risk_use_cases import get_scoring_service
from infrastructure.dependencies.use_cases.admin_stats_use_cases import (
    get_generate_company_insights_use_case,
)
from infrastructure.dependencies.repositories.database_repos import (
    get_alt_risk_score_repository,
    get_financial_statement_repository,
    get_company_repository,
    get_social_footprint_repository,
)
from infrastructure.dependencies.llm import get_llm_factory
from infrastructure.dependencies.use_cases.file_use_cases import get_file_repository
from infrastructure.dependencies.services.chart_services import (
    get_chart_generation_service,
)
from infrastructure.dependencies.services.file_upload_service import (
    get_file_upload_service,
)
from application.services.attachment_processing_service import (
    AttachmentProcessingService,
)
from application.services.chart_generation_service import ChartGenerationService
from application.services.file_upload_service import FileUploadService
from .social_use_cases import get_scrape_all_networks, get_scrape_single_network


def get_send_agent_message_use_case(
    repo: IAgentRepository = Depends(get_agent_repository),
    company_uc: GetCompanyByRucUseCase = Depends(get_company_by_ruc_use_case),
    update_company_uc=Depends(get_update_company_by_ruc_use_case),
    file_repository: FileRepositoryImpl = Depends(get_file_repository),
    scoring_service=Depends(get_scoring_service),  # type: ignore
    chart_service: ChartGenerationService = Depends(get_chart_generation_service),
    file_upload_service: FileUploadService = Depends(get_file_upload_service),
) -> SendAgentMessageUseCase:
    llm_factory = get_llm_factory()
    attachment_service = AttachmentProcessingService(
        file_repository=file_repository,
    )
    return SendAgentMessageUseCase(
        repo,
        file_repo=file_repository,
        llm_factory=llm_factory,
        company_profile_uc=company_uc,
        update_company_uc=update_company_uc,
        risk_scoring_service=scoring_service,
        attachment_service=attachment_service,
        chart_generation_service=chart_service,
        file_upload_service=file_upload_service,
        social_scrape_all_uc=None,
        social_scrape_single_factory=get_scrape_single_network,
    )


def get_list_agent_sessions_use_case(
    repo: IAgentRepository = Depends(get_agent_repository),
) -> ListAgentSessionsUseCase:
    return ListAgentSessionsUseCase(repo)


def get_list_agent_messages_use_case(
    repo: IAgentRepository = Depends(get_agent_repository),
) -> ListAgentMessagesUseCase:
    return ListAgentMessagesUseCase(repo)


def get_delete_agent_session_use_case(
    repo: IAgentRepository = Depends(get_agent_repository),
) -> DeleteAgentSessionUseCase:
    return DeleteAgentSessionUseCase(repo)


def get_clear_agent_session_use_case(
    repo: IAgentRepository = Depends(get_agent_repository),
) -> ClearAgentSessionUseCase:
    return ClearAgentSessionUseCase(repo)


def get_update_agent_session_use_case(
    repo: IAgentRepository = Depends(get_agent_repository),
) -> UpdateAgentSessionUseCase:
    return UpdateAgentSessionUseCase(repo)


def get_analyze_session_companies_use_case(
    repo: IAgentRepository = Depends(get_agent_repository),
    scoring_service=Depends(get_scoring_service),  # type: ignore
):
    """Factory del use case de análisis de compañías de sesión.

    Inyecta RiskScoringService real para evitar que llegue un objeto Depends al dashboard_uc.
    """
    dashboard_uc = GetDashboardDataUseCase(
        score_repo=get_alt_risk_score_repository(),
        fin_repo=get_financial_statement_repository(),
        company_repo=get_company_repository(),
        risk_scoring_service=scoring_service,
    )
    insights_uc = get_generate_company_insights_use_case()
    company_profile_uc = get_company_by_ruc_use_case()
    social_footprint_repo = get_social_footprint_repository()
    llm_factory = get_llm_factory()

    return AnalyzeSessionCompaniesUseCase(
        agent_repository=repo,
        dashboard_uc=dashboard_uc,
        company_profile_uc=company_profile_uc,
        insights_uc=insights_uc,
        social_footprint_repo=social_footprint_repo,
        llm_factory=llm_factory,
    )


__all__ = [
    "get_send_agent_message_use_case",
    "get_list_agent_sessions_use_case",
    "get_list_agent_messages_use_case",
    "get_delete_agent_session_use_case",
    "get_clear_agent_session_use_case",
    "get_update_agent_session_use_case",
    "get_analyze_session_companies_use_case",
]
