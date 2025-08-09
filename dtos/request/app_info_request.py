from pydantic import BaseModel, Field


class UpdateAppInfoRequestDTO(BaseModel):
    site_name: str = Field(..., description="Nombre del sitio")
    site_icon: str = Field(..., description="URL del icono")
    site_logo: str = Field(..., description="URL del logo")
