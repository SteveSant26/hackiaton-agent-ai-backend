from typing import Optional

from application.mixins.dto_mapper_mixin import (
    BidirectionalMapper,
    DTOToEntityMapper,
    EntityToDTOMapper,
)
from application.mixins.logging_mixin import LoggingMixin
from domain.entities.user.user import UserEntity
from dtos.request.user.user_request_dto import UserRegistrationRequestDTO
from dtos.response.user.user_response import UserBaseResponseDTO


class UserEntityToDTOMapper(
    EntityToDTOMapper[UserEntity, UserBaseResponseDTO], LoggingMixin
):
    """Mapper de UserEntity a UserResponseDTO."""

    def __init__(self):
        super().__init__()

    def to_dto(self, entity: UserEntity) -> UserBaseResponseDTO:
        """
        Convierte una entidad User a DTO de respuesta.

            Args:
                entity: La entidad User a convertir

            Returns:
                UserResponseDTO: El DTO de respuesta convertido
        """
        self.logger.debug(
            f"Converting UserEntity to UserResponseDTO for user: {entity.user_id}"
        )

        try:
            if entity.created_at is None:
                # Omitir para que default_factory del modelo asigne valor
                dto = UserBaseResponseDTO(
                    user_id=str(entity.user_id or ""),
                    email=entity.email,
                )
            else:
                dto = UserBaseResponseDTO(
                    user_id=str(entity.user_id or ""),
                    email=entity.email,
                    created_at=entity.created_at,
                )

            self.logger.debug("Successfully mapped UserEntity to UserResponseDTO")
            return dto

        except Exception as e:
            self.logger.error(f"Error converting UserEntity to DTO: {str(e)}")
            raise


class UserDTOToEntityMapper(
    DTOToEntityMapper[UserRegistrationRequestDTO, UserEntity], LoggingMixin
):
    """Mapper de UserRegistrationRequestDTO a UserEntity."""

    def __init__(self):
        super().__init__()

    def to_entity(
        self,
        dto: UserRegistrationRequestDTO,
        user_id: Optional[str] = None,
    ) -> UserEntity:
        """
        Convierte un DTO de registro User a entidad.

        Args:
            dto: El DTO de registro a convertir
            user_id: ID del usuario (opcional para creación)
            role: Rol del usuario
            virtual_currency: Moneda virtual inicial

        Returns:
            UserEntity: La entidad convertida
        """
        self.logger.debug(
            f"Converting UserRegistrationRequestDTO to UserEntity for email: {dto.email}"
        )

        try:
            entity = UserEntity(
                user_id=user_id,
                email=dto.email,
                hashed_password=dto.password,  # Nota: debería ser hasheada antes de llegar aquí
            )

            self.logger.debug(
                "Successfully mapped UserRegistrationRequestDTO to UserEntity"
            )
            return entity

        except Exception as e:
            self.logger.error(f"Error converting DTO to UserEntity: {str(e)}")
            raise


class UserBidirectionalMapper(
    BidirectionalMapper[UserEntity, UserBaseResponseDTO], LoggingMixin
):
    """Mapper bidireccional para User."""

    def __init__(self):
        super().__init__()
        self.entity_to_dto = UserEntityToDTOMapper()
        self.dto_to_entity = UserDTOToEntityMapper()

    def to_dto(self, entity: UserEntity) -> UserBaseResponseDTO:
        """
        Convierte entidad a DTO de respuesta.

            Args:
                entity: La entidad a convertir

            Returns:
                UserResponseDTO: El DTO convertido
        """
        self.logger.debug(
            f"Converting UserEntity to UserResponseDTO (bidirectional) for user: {entity.user_id}"
        )
        return self.entity_to_dto.to_dto(entity)

    def to_entity(self, dto: UserBaseResponseDTO) -> UserEntity:
        """
        Convierte DTO de respuesta a entidad.

            Args:
                dto: El DTO de respuesta a convertir

            Returns:
                UserEntity: La entidad convertida
        """
        self.logger.debug(
            f"Converting UserResponseDTO to UserEntity for user: {dto.user_id}"
        )
        # Nota: Esta conversión es limitada ya que UserResponseDTO no contiene password
        return UserEntity(
            user_id=dto.user_id,
            email=dto.email,
            hashed_password="",  # No disponible en el DTO de respuesta
            created_at=dto.created_at,
        )
