from __future__ import annotations


from domain.repositories.admin_stats_repository import IAdminStatsRepository
from infrastructure.db.repositories.admin_stats_repository_impl import (
    BeanieAdminStatsRepository,
)
from infrastructure.dependencies.repositories.agent_repos import get_agent_repository
from infrastructure.db.repositories.file_repository_impl import FileRepositoryImpl
from infrastructure.dependencies.repositories.database_repos import get_user_repository
from fastapi import Depends


def get_file_repository() -> FileRepositoryImpl:
    """Proveedor local para evitar ciclo de import con use_cases.file_use_cases.

    (Ese módulo puede importar a su vez dependencias que re-importan repositories.)
    """
    return FileRepositoryImpl()


def get_admin_stats_repository(
    user_repo=Depends(get_user_repository),
    agent_repo=Depends(get_agent_repository),
    file_repo=Depends(get_file_repository),
) -> IAdminStatsRepository:
    return BeanieAdminStatsRepository(
        user_repo=user_repo,
        agent_repo=agent_repo,
        file_repo=file_repo,
    )


__all__ = ["get_admin_stats_repository"]
