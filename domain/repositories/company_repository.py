from abc import abstractmethod
from typing import Optional

from api.http.common.filters.base_filter import BaseFilterParams
from domain.entities.company import CompanyEntity
from .base_repository import IBaseRepository

from .common import ModelType


class ICompanyRepository(IBaseRepository[CompanyEntity, BaseFilterParams, ModelType]):
    """Repositorio específico para la informacion de la aplicación."""

    @abstractmethod
    async def get_company_info(self) -> Optional[CompanyEntity]: ...
