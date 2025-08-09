from abc import abstractmethod
from typing import Optional

from application.common import BaseFilterParams
from domain.entities.company import CompanyEntity
from .base_repository import IBaseRepository

from .common import ModelType


class ICompanyRepository(IBaseRepository[CompanyEntity, BaseFilterParams, ModelType]):
    """Repositorio específico para empresas."""

    @abstractmethod
    async def get_company_info(self) -> Optional[CompanyEntity]: ...
