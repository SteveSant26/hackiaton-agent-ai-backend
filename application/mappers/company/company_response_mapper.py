from application.mixins.dto_mapper_mixin import EntityToDTOMapper
from domain.entities.company import CompanyEntity
from dtos.response.company.company_response_dto import CompanyResponseDTO


class CompanyEntityToDTOMapper(EntityToDTOMapper[CompanyEntity, CompanyResponseDTO]):
    def to_dto(self, entity: CompanyEntity) -> CompanyResponseDTO:
        return CompanyResponseDTO(**entity.model_dump())
