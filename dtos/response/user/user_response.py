from dtos.common.constants import (
    EXAMPLE_CREATED_AT,
    EXAMPLE_EMAIL,
    EXAMPLE_USER_ID,
)
from pydantic import Field

from ..time_stamp_base import TimeStampBase


class UserBaseResponseDTO(TimeStampBase):
    """DTO base para respuesta de usuario (información básica)"""

    user_id: str = Field(..., description="ID único del usuario")
    email: str = Field(..., description="Email del usuario")

    class Config:
        json_schema_extra = {
            "example": {
                "user_id": EXAMPLE_USER_ID,
                "email": EXAMPLE_EMAIL,
                "created_at": EXAMPLE_CREATED_AT,
            }
        }
