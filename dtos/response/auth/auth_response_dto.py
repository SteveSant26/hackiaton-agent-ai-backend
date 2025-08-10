from pydantic import BaseModel, Field

from dtos.common.constants import (EXAMPLE_CREATED_AT, EXAMPLE_EMAIL,
                                   EXAMPLE_TOKEN, EXAMPLE_USER_ID)

from ..user.user_response import UserBaseResponseDTO


class TokenResponseDTO(BaseModel):
    """DTO para respuesta de token de autenticación"""

    access_token: str = Field(
        ...,
        description="Token de acceso JWT",
    )
    token_type: str = Field(
        default="bearer", description="Tipo de token", example="bearer"
    )  # type: ignore

    class Config:
        json_schema_extra = {
            "example": {
                "access_token": EXAMPLE_TOKEN,
                "token_type": "bearer",
            }
        }


class LoginResponseDTO(BaseModel):
    """DTO para respuesta completa de login"""

    token: TokenResponseDTO = Field(..., description="Información del token")
    user: UserBaseResponseDTO = Field(..., description="Información del usuario")

    class Config:
        json_schema_extra = {
            "example": {
                "token": {
                    "access_token": EXAMPLE_TOKEN,
                    "token_type": "bearer",
                },
                "user": {
                    "user_id": EXAMPLE_USER_ID,
                    "email": EXAMPLE_EMAIL,
                    "created_at": EXAMPLE_CREATED_AT,
                },
            }
        }
