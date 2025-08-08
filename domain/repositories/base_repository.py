from abc import ABC, abstractmethod
from typing import Generic, List, Optional, Tuple

from application.common import SortParams, PaginationParams

from .common import EntityType, FilterType, ModelType


class IReadOnlyRepository(ABC, Generic[EntityType, FilterType, ModelType]):
    """Repositorio de solo lectura para operaciones de consulta."""

    @abstractmethod
    async def get_paginated(
        self,
        pagination: PaginationParams,
        filters: Optional[FilterType] = None,
        sort_params: Optional[SortParams] = None,
    ) -> Tuple[List[EntityType], int]:
        """Obtiene entidades paginadas con filtros y ordenamiento."""

    @abstractmethod
    async def get_by_id(self, entity_id: str) -> Optional[EntityType]:
        """Obtiene una entidad por ID."""

    # Nota: Para repositorios no ORM (p.ej. Mongo), este método no aplica.
    # Se mantiene por compatibilidad con implementaciones ORM.
    def _model_to_entity(self, model: ModelType) -> EntityType:  # type: ignore[empty-body]
        ...


class IWriteOnlyRepository(ABC, Generic[EntityType, ModelType]):
    """Repositorio de escritura para operaciones de modificación."""

    @abstractmethod
    async def save(self, entity: EntityType) -> EntityType:
        """Guarda una entidad."""

    @abstractmethod
    async def delete(self, entity_id: str) -> None:
        """Elimina una entidad por ID."""

    @abstractmethod
    async def update(self, entity_id: str, entity: EntityType) -> EntityType:
        """Actualiza una entidad."""

    # Nota: Para repositorios no ORM (p.ej. Mongo), este método no aplica.
    # Se mantiene por compatibilidad con implementaciones ORM.
    def _entity_to_model(self, entity: EntityType) -> ModelType:  # type: ignore[empty-body]
        ...


class IBaseRepository(
    IReadOnlyRepository[EntityType, FilterType, ModelType],
    IWriteOnlyRepository[EntityType, ModelType],
    Generic[EntityType, FilterType, ModelType],
):
    """Repositorio completo que combina operaciones de lectura y escritura."""
