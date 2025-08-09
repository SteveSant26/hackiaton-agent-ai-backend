from application.mappers import CompanyEntityToDTOMapper
from application.mixins.dto_mapper_mixin import EntityToDTOMapper


def get_company_mapper() -> EntityToDTOMapper:
    return CompanyEntityToDTOMapper()


__all__ = ["get_company_mapper"]
