from typing import Optional, Union

from application.mixins.dto_mapper_mixin import (BidirectionalMapper,
                                                 DTOToEntityMapper,
                                                 EntityToDTOMapper)
from application.mixins.logging_mixin import LoggingMixin
from domain.entities.user.user import UserEntity
from domain.enums.user_roles import UserRole
from dtos.request.auth.auth_request import UserCreateRequestDTO
from dtos.request.user.user_request_dto import UserRegistrationRequestDTO
from dtos.response.user.user_response import UserBaseResponseDTO


class UserEntityToDTOMapper(
    EntityToDTOMapper[UserEntity, UserBaseResponseDTO], LoggingMixin
):
    """Mapper de UserEntity a UserResponseDTO."""

    def __init__(self):
        super().__init__()

    def entity_to_dto(self, entity: UserEntity) -> UserBaseResponseDTO:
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
            # Ensure required string fields are non-None to satisfy Pydantic validators
            safe_username = entity.username or ""
            safe_email = entity.email or ""

            dto = UserBaseResponseDTO(
                user_id=str(entity.user_id or ""),
                username=safe_username,
                email=safe_email,
                role=entity.role,
                created_at=entity.created_at or None,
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

    def dto_to_entity(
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
                username=dto.username,
                email=dto.email,
                role=dto.role or UserRole.USER,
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
        self.entity_to_dto_mapper = UserEntityToDTOMapper()
        self.dto_to_entity_mapper = UserDTOToEntityMapper()

    def entity_to_dto(self, entity: UserEntity) -> UserBaseResponseDTO:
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
        return self.entity_to_dto_mapper.entity_to_dto(entity)

    def dto_to_entity(
        self, dto: Union[UserBaseResponseDTO, UserCreateRequestDTO]
    ) -> UserEntity:
        """
        Convierte un DTO a entidad.

            Args:
                dto: Puede ser un DTO de respuesta (UserBaseResponseDTO) o un
                     DTO de creación (UserCreateRequestDTO)

            Returns:
                UserEntity: La entidad convertida
        """
        if isinstance(dto, UserCreateRequestDTO):
            # Conversión desde DTO de creación (no tiene user_id todavía)
            self.logger.debug(
                f"Converting UserCreateRequestDTO to UserEntity for email: {dto.email}"
            )
            return UserEntity(
                user_id=None,
                username=dto.username,
                email=dto.email,
                hashed_password="",  # Se establecerá después de hashear
                role=dto.role or UserRole.USER,
            )
        else:
            # Conversión desde DTO de respuesta (ya existente)
            self.logger.debug(
                f"Converting UserResponseDTO to UserEntity for user: {dto.user_id}"
            )
            # Nota: Esta conversión es limitada ya que UserResponseDTO no contiene password
            return UserEntity(
                user_id=dto.user_id,
                username=dto.username,
                email=dto.email,
                hashed_password="",
                role=dto.role,
                created_at=dto.created_at,
            )
