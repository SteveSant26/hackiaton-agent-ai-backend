from application.mixins.dto_mapper_mixin import EntityToDTOMapper
from domain.entities.company import CompanyEntity
from dtos.response.company.company_response_dto import (
    CompanyResponseDTO,
    CompanyAdditionalInfoDTO,
)


class CompanyEntityToDTOMapper(EntityToDTOMapper[CompanyEntity, CompanyResponseDTO]):
    def entity_to_dto(self, entity: CompanyEntity) -> CompanyResponseDTO:
        data = entity.model_dump()
        add = data.get("additional")
        if add is not None:
            data["additional"] = CompanyAdditionalInfoDTO(**add)
        return CompanyResponseDTO(**data)
