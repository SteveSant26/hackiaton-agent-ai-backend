from __future__ import annotations

from abc import abstractmethod

from domain.entities.financial_statement import FinancialStatementEntity
from .base_repository import IBaseRepository
from application.common import BaseFilterParams
from .common import ModelType


class IFinancialStatementRepository(
    IBaseRepository[FinancialStatementEntity, BaseFilterParams, ModelType]
):
    @abstractmethod
    async def get_latest(self, tax_id: str, limit: int = 3) -> list[FinancialStatementEntity]: ...
