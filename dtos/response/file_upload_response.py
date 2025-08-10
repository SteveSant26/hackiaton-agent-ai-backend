from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class FileUploadResponseDTO(BaseModel):
    id: str = Field(..., description="ID del archivo (ObjectId como string)")
    url: str = Field(..., description="URL pública del archivo")
    filename: str = Field(..., description="Nombre almacenado (normalizado/UUID)")
    original_filename: str = Field(..., description="Nombre original subido")
    content_type: str = Field(..., description="MIME type final en storage")
    type_file: str = Field(..., description="Clasificación simple: image|pdf|document")
    converted: bool = Field(
        ..., description="Se convirtió (ej. a PDF) durante la carga"
    )
    original_extension: Optional[str] = Field(
        None, description="Extensión original ('.pdf', '.jpg', etc.)"
    )
    width: Optional[int] = Field(
        None, description="Ancho en px (solo imágenes si se pudo determinar)"
    )
    height: Optional[int] = Field(
        None, description="Alto en px (solo imágenes si se pudo determinar)"
    )
    sha256: Optional[str] = Field(
        None, description="Hash SHA256 del contenido para deduplicación"
    )
    size: Optional[int] = Field(
        None, description="Tamaño en bytes (si se calculó en persistencia)"
    )
    bucket: Optional[str] = Field(None, description="Bucket/GridFS namespace")

    model_config = {
        "json_schema_extra": {
            "example": {
                "id": "6650f2d2b7a1c1c9f4b0e123",
                "url": "https://api.example.com/files/6650f2d2b7a1c1c9f4b0e123",
                "filename": "3f2a1bce-9d7a-4a2e-9f1a-2c7d0a9b3c4d.pdf",
                "original_filename": "reporte.docx",
                "content_type": "application/pdf",
                "type_file": "pdf",
                "converted": True,
                "original_extension": ".docx",
                "width": None,
                "height": None,
                "sha256": "b5a2c962...",
                "size": 482930,
                "bucket": "fs",
            }
        }
    }


__all__ = ["FileUploadResponseDTO"]
