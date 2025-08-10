from typing import Optional

from pydantic import BaseModel, EmailStr, Field, field_validator

from domain.enums.user_roles import UserRole
from dtos.common.constants import (EXAMPLE_CONFIRM_PSW, EXAMPLE_EMAIL,
                                   EXAMPLE_PSW, EXAMPLE_USER_ROLE,
                                   EXAMPLE_USERNAME)


class UserRegistrationRequestDTO(BaseModel):
    """DTO para registro de usuario"""

    email: EmailStr = Field(..., description="Email del usuario")

    username: str = Field(..., description="Nombre de usuario")
    role: Optional[UserRole] = Field(..., description="Rol del usuario")
    password: str = Field(
        ..., min_length=8, description="Contraseña del usuario (mínimo 8 caracteres)"
    )
    confirm_password: str = Field(..., description="Confirmación de la contraseña")

    @field_validator("confirm_password", mode="before")
    def password_match(cls, value: str, info) -> str:
        """Valida que la contraseña y la confirmación coincidan"""
        password = info.data.get("password") if hasattr(info, "data") else None
        if password is not None and value != password:
            raise ValueError("Las contraseñas no coinciden")
        return value

    class Config:
        json_schema_extra = {
            "example": {
                "email": EXAMPLE_EMAIL,
                "username": EXAMPLE_USERNAME,
                "role": EXAMPLE_USER_ROLE,
                "password": EXAMPLE_PSW,
                "confirm_password": EXAMPLE_CONFIRM_PSW,
            }
        }
