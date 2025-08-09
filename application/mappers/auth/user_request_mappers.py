from application.mixins import DTOToEntityMapper, LoggingMixin
from domain.entities.user.user import UserEntity
from domain.enums.user_roles import UserRole
from dtos.request.auth.auth_request import UserCreateRequestDTO


class UserCreateDTOToEntityMapper(
    DTOToEntityMapper[UserCreateRequestDTO, UserEntity], LoggingMixin
):
    """Convierte UserCreateRequestDTO a UserEntity."""

    def __init__(self):
        super().__init__()

    def dto_to_entity(self, dto: UserCreateRequestDTO) -> UserEntity:
        """Convierte UserCreateRequestDTO a UserEntity."""
        self.logger.debug(
            f"Converting UserCreateRequestDTO to UserEntity for email: {dto.email}"
        )

        try:
            entity = UserEntity(
                user_id=None,  # Se asigna en el repositorio
                username=dto.username,
                email=dto.email,
                role=dto.role,
                hashed_password="",  # Se asigna después del hash
            )

            self.logger.debug(
                "Successfully converted UserCreateRequestDTO to UserEntity"
            )
            return entity

        except Exception as e:
            self.logger.error(
                f"Error converting UserCreateRequestDTO to UserEntity: {str(e)}"
            )
            raise
