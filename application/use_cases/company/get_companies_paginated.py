from application.mixins.dto_mapper_mixin import EntityToDTOMapper
from application.use_cases.base_use_case import BasePaginatedUseCase
from domain.repositories.company_repository import ICompanyRepository
from dtos.response.company.company_response_dto import CompanyResponseDTO


class GetCompaniesPaginatedUseCase(BasePaginatedUseCase[CompanyResponseDTO]):
    def __init__(
        self, company_repo: ICompanyRepository, company_mapper: EntityToDTOMapper
    ):
        super().__init__(company_repo, company_mapper)
