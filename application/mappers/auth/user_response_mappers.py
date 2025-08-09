from application.mixins import EntityToDTOMapper, LoggingMixin
import datetime
from domain.entities.user.user import UserEntity
from dtos.response.user.user_response import UserBaseResponseDTO, UserBaseResponseDTO


class UserEntityToDTOMapper(
    EntityToDTOMapper[UserEntity, UserBaseResponseDTO], LoggingMixin
):
    """Convierte UserEntity a UserResponseDTO."""

    def __init__(self):
        super().__init__()

    def to_dto(self, entity: UserEntity) -> UserBaseResponseDTO:
        """Convierte UserEntity a UserResponseDTO."""
        self.logger.debug(
            f"Converting UserEntity to UserResponseDTO for user: {entity.user_id}"
        )

        try:
            if entity.created_at is None:
                dto = UserBaseResponseDTO(
                    user_id=str(entity.user_id),
                    email=entity.email,
                )
            else:
                dto = UserBaseResponseDTO(
                    user_id=str(entity.user_id),
                    email=entity.email,
                    created_at=entity.created_at,
                )

            self.logger.debug("Successfully converted UserEntity to UserResponseDTO")
            return dto

        except Exception as e:
            self.logger.error(
                f"Error converting UserEntity to UserResponseDTO: {str(e)}"
            )
            raise
