from __future__ import annotations

from fastapi import Depends

from application.use_cases.admin.get_admin_stats_use_case import GetAdminStatsUseCase
from domain.repositories.admin_stats_repository import IAdminStatsRepository
from ..repositories.admin_stats_repo import get_admin_stats_repository


def get_admin_stats_use_case(
    repo: IAdminStatsRepository = Depends(get_admin_stats_repository),
) -> GetAdminStatsUseCase:
    return GetAdminStatsUseCase(repo)


__all__ = ["get_admin_stats_use_case"]
