from pydantic import Field

from domain.enums.user_roles import UserRole
from dtos.common.constants import (EXAMPLE_CREATED_AT, EXAMPLE_EMAIL,
                                   EXAMPLE_USER_ID, EXAMPLE_USER_ROLE,
                                   EXAMPLE_USERNAME)

from ..time_stamp_base import TimeStampBase


class UserBaseResponseDTO(TimeStampBase):
    """DTO base para respuesta de usuario (información básica)"""

    user_id: str = Field(..., description="ID único del usuario")
    username: str = Field(..., description="Nombre de usuario")
    email: str = Field(..., description="Email del usuario")
    role: UserRole = Field(..., description="Rol del usuario")

    class Config:
        json_schema_extra = {
            "example": {
                "user_id": EXAMPLE_USER_ID,
                "email": EXAMPLE_EMAIL,
                "created_at": EXAMPLE_CREATED_AT,
                "username": EXAMPLE_USERNAME,
                "role": EXAMPLE_USER_ROLE,
            }
        }
