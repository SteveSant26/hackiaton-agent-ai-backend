from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class FileMetaResponseDTO(BaseModel):
    id: str = Field(..., description="ID del archivo (ObjectId de GridFS)")
    filename: str = Field(..., description="Nombre del archivo (original o convertido)")
    content_type: str = Field(..., description="MIME type del archivo almacenado")
    type_file: str = Field(..., description="Clasificación: pdf | image | document")
    converted: bool = Field(..., description="Si el archivo fue convertido")
    original_extension: Optional[str] = Field(
        None, description="Extensión original antes de conversión si aplica"
    )
    extracted_available: bool = Field(
        False, description="Existe texto extraído almacenado"
    )
    extracted_at: Optional[str] = Field(
        None, description="Fecha ISO de extracción de texto si existe"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "id": "6650f2d2b7a1c1c9f4b0e123",
                "filename": "reporte.pdf",
                "content_type": "application/pdf",
                "type_file": "pdf",
                "converted": True,
                "original_extension": ".docx",
                "extracted_available": True,
                "extracted_at": "2025-08-09T12:30:15.123456",
            }
        }


__all__ = ["FileMetaResponseDTO"]
