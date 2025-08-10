import datetime

from application.mixins import EntityToDTOMapper, LoggingMixin
from domain.entities.user.user import UserEntity
from dtos.response.user.user_response import UserBaseResponseDTO


class UserEntityToDTOMapper(
    EntityToDTOMapper[UserEntity, UserBaseResponseDTO], LoggingMixin
):
    """Convierte UserEntity a UserResponseDTO."""

    def __init__(self):
        super().__init__()

    def entity_to_dto(self, entity: UserEntity) -> UserBaseResponseDTO:
        """Convierte UserEntity a UserResponseDTO."""
        self.logger.debug(
            f"Converting UserEntity to UserResponseDTO for user: {entity.user_id}"
        )

        try:

            # Ensure username is always a string; fallback to email local-part if missing
            safe_username = entity.username or (
                entity.email.split("@")[0] if entity.email else "user"
            )

            dto = UserBaseResponseDTO(
                user_id=str(entity.user_id),
                username=safe_username,
                email=entity.email,
                role=entity.role,
                created_at=entity.created_at
                or datetime.datetime.now(datetime.timezone.utc),
            )

            self.logger.debug("Successfully converted UserEntity to UserResponseDTO")
            return dto

        except Exception as e:
            self.logger.error(
                f"Error converting UserEntity to UserResponseDTO: {str(e)}"
            )
            raise
