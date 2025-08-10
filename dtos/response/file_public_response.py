from __future__ import annotations

from pydantic import BaseModel, Field


class FilePublicResponseDTO(BaseModel):
    id: str = Field(..., description="ID del archivo (GridFS ObjectId)")
    url: str = Field(..., description="URL pública para acceder al archivo")
    filename: str = Field(..., description="Nombre original o normalizado del archivo")
    content_type: str = Field(..., description="MIME type detectado")
    type_file: str = Field(
        ..., description="Clasificación simple: pdf | image | document"
    )
    converted: bool = Field(..., description="Indica si fue convertido (p.ej. a PDF)")
    source_extension: str | None = Field(
        None, description="Extensión original antes de conversión si aplica"
    )
    extracted_available: bool = Field(
        False, description="Si existe texto extraído almacenado para el archivo"
    )
    # Campos adicionales para trazabilidad en admin y cabeceras de chat
    owner_id: str | None = Field(
        None, description="ID del usuario propietario del archivo"
    )
    session_id: str | None = Field(
        None, description="ID de la sesión a la que pertenece el archivo"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "id": "6650f2d2b7a1c1c9f4b0e123",
                "url": "https://api.example.com/files/6650f2d2b7a1c1c9f4b0e123",
                "filename": "reporte.pdf",
                "content_type": "application/pdf",
                "type_file": "pdf",
                "converted": True,
                "source_extension": ".docx",
                "extracted_available": True,
                "owner_id": "64fa1e...",
                "session_id": "session-abc123",
            }
        }


__all__ = ["FilePublicResponseDTO"]
