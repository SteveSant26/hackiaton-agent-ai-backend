from pydantic import Field

from .time_stamp_base import TimeStampBase


class AppInfoResponseDTO(TimeStampBase):
    """DTO para respuesta de información de la aplicación"""

    site_name: str = Field(..., description="Nombre del sitio")
    site_icon: str = Field(..., description="Icono del sitio")
    site_logo: str = Field(..., description="Logo del sitio")

    class Config:
        json_schema_extra = {
            "example": {
                "site_name": "My App",
                "site_icon": "https://example.com/icon.png",
                "site_logo": "https://example.com/logo.png",
            }
        }
