from __future__ import annotations

from application.use_cases.base_use_case import BaseUseCase
from domain.repositories.admin_stats_repository import IAdminStatsRepository
from dtos.response.admin_stats_response import AdminStatsResponseDTO
from infrastructure.logging import log_execution, log_performance


class GetAdminStatsUseCase(BaseUseCase[int, AdminStatsResponseDTO]):
    def __init__(self, repo: IAdminStatsRepository):
        super().__init__()
        self.repo = repo

    @log_execution(include_args=True, include_result=False, log_level="INFO")
    @log_performance(threshold_seconds=1.0)
    async def execute(self, days: int = 30) -> AdminStatsResponseDTO:
        return await self.repo.get_stats(days)
