from fastapi import Depends

from application.use_cases.agent import (
    ClearAgentSessionUseCase,
    DeleteAgentSessionUseCase,
    ListAgentMessagesUseCase,
    ListAgentSessionsUseCase,
    SendAgentMessageUseCase,
    UpdateAgentSessionUseCase,
)
from application.use_cases.agent.analyze_session_companies import AnalyzeSessionCompaniesUseCase
from application.use_cases.company.get_company_by_ruc import GetCompanyByRucUseCase
from domain.repositories.agent_repository import IAgentRepository
from infrastructure.dependencies.repositories.agent_repos import get_agent_repository
from infrastructure.db.repositories.file_repository_impl import FileRepositoryImpl
from infrastructure.dependencies.use_cases.company_use_cases import (
    get_company_by_ruc_use_case,
)
from infrastructure.dependencies.llm import get_llm_factory
from infrastructure.dependencies.use_cases.file_use_cases import get_file_repository
from application.services.attachment_processing_service import AttachmentProcessingService


def get_send_agent_message_use_case(
    repo: IAgentRepository = Depends(get_agent_repository),
    company_uc: GetCompanyByRucUseCase = Depends(get_company_by_ruc_use_case),
    file_repository: FileRepositoryImpl = Depends(get_file_repository),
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
        attachment_service=attachment_service,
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
):
    # Reutilizamos dashboard + insights use cases existentes
    from infrastructure.dependencies.use_cases.admin_stats_use_cases import (
        get_dashboard_use_case,
        get_generate_company_insights_use_case,
    )
    dash_uc = get_dashboard_use_case()
    insights_uc = get_generate_company_insights_use_case()
    from infrastructure.dependencies.llm import get_llm_factory

    llm_factory = get_llm_factory()
    return AnalyzeSessionCompaniesUseCase(
        agent_repository=repo,
        dashboard_uc=dash_uc,
        insights_uc=insights_uc,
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
