from typing import Dict

from application.mixins.dto_mapper_mixin import EntityToDTOMapper
from domain.entities.company import CompanyEntity
from domain.interfaces.company_scrapper import ICompanyDataSource
from domain.interfaces.base_use_case import BaseUseCase
from domain.repositories.company_repository import ICompanyRepository
from dtos.response.company.company_response_dto import CompanyResponseDTO


class GetCompanyByRucUseCase(BaseUseCase[str, CompanyResponseDTO]):
    """Obtiene info de empresa por RUC usando el scraper y la persiste (upsert)."""

    def __init__(
        self,
        company_repo: ICompanyRepository,
        data_source: ICompanyDataSource,
        company_mapper: EntityToDTOMapper,
    ):
        super().__init__()
        self.company_repo = company_repo
        self.data_source = data_source
        self.company_mapper = company_mapper

    async def execute(self, ruc: str) -> CompanyResponseDTO:
        raw: Dict = await self.data_source.get_company_info_by_ruc(ruc)
        entity = CompanyEntity(**raw)
        saved = await self.company_repo.save(entity)
        return self.company_mapper.to_dto(saved)
