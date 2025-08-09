from abc import ABC, abstractmethod
from typing import Generic, List, TypeVar

EntityType = TypeVar("EntityType")  # Entity type
DTOType = TypeVar("DTOType")  # DTO type


class EntityToDTOMapper(ABC, Generic[EntityType, DTOType]):
    """Mapper genérico de entidades a DTOs."""

    @abstractmethod
    def entity_to_dto(self, entity: EntityType) -> DTOType:
        """Convierte una entidad a DTO."""

    def entities_to_dto_list(self, entities: List[EntityType]) -> List[DTOType]:
        """Convierte una lista de entidades a DTOs."""
        return [self.entity_to_dto(entity) for entity in entities]


class DTOToEntityMapper(Generic[DTOType, EntityType]):
    """Mapper genérico de DTOs a entidades."""

    @abstractmethod
    def dto_to_entity(self, dto: DTOType) -> EntityType:
        """Convierte un DTO a entidad."""

    def dtos_to_entity_list(self, dtos: List[DTOType]) -> List[EntityType]:
        """Convierte una lista de DTOs a entidades."""
        return [self.dto_to_entity(dto) for dto in dtos]


class BidirectionalMapper(
    EntityToDTOMapper[EntityType, DTOType],
    DTOToEntityMapper[DTOType, EntityType],
    Generic[EntityType, DTOType],
):
    """Mapper bidireccional entre entidades y DTOs."""
