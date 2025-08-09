from typing import Optional

from pydantic import BaseModel, EmailStr, Field, field_validator

from domain.enums.user_roles import UserRole


class UpdateUserRequestDTO(BaseModel):
    """DTO para actualizar un usuario (campos opcionales)."""

    email: Optional[EmailStr] = Field(None, description="Email del usuario")
    username: Optional[str] = Field(None, description="Nombre de usuario")
    role: Optional[UserRole] = Field(None, description="Rol del usuario")
    password: Optional[str] = Field(
        None, min_length=8, description="Nueva contraseña (mínimo 8 caracteres)"
    )
    confirm_password: Optional[str] = Field(
        None, description="Confirmación de la contraseña"
    )

    @field_validator("confirm_password", mode="before")
    def password_match(cls, value: Optional[str], info):
        """Si ambas están presentes, deben coincidir."""
        password = info.data.get("password") if hasattr(info, "data") else None
        if password and value is not None and value != password:
            raise ValueError("Las contraseñas no coinciden")
        return value
