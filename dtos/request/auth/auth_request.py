from typing import Optional

from pydantic import BaseModel, EmailStr, Field, field_validator

from domain.enums import UserRole
from dtos.common.constants import (EXAMPLE_EMAIL, EXAMPLE_PSW,
                                   EXAMPLE_USER_ROLE, EXAMPLE_USERNAME)

from .validators import password_validator


class UserCreateRequestDTO(BaseModel):
    """DTO para crear un nuevo usuario.

    Campos:
        username: obligatorio
        email: obligatorio
        role: opcional (default=user)
        password: obligatorio (validado con reglas fuertes)
    """

    username: str
    email: EmailStr
    role: UserRole = Field(default=UserRole.USER)
    password: str

    @field_validator("password", mode="before")
    @classmethod
    def validate_password(cls, value: str) -> str:
        """Valida el formato de la contraseña"""
        return password_validator(value)

    class Config:
        json_schema_extra = {
            "example": {
                "email": EXAMPLE_EMAIL,
                "username": EXAMPLE_USERNAME,
                "password": EXAMPLE_PSW,
                "role": EXAMPLE_USER_ROLE,
            }
        }


class LoginRequestDTO(BaseModel):
    """DTO para request de login de usuario"""

    email: EmailStr = Field(..., description="Email del usuario")
    password: str = Field(
        ...,
        min_length=6,
        description="Contraseña del usuario",
    )

    class Config:
        json_schema_extra = {
            "example": {"email": EXAMPLE_EMAIL, "password": EXAMPLE_PSW}
        }
