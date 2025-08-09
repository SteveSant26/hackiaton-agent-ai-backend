from typing import Optional

from pydantic import BaseModel, Field


class TranscriptionRequestDTO(BaseModel):
    """DTO para parámetros de transcripción de audio.

    Nota: El archivo de audio se envía como multipart/form-data (UploadFile) y no se
    modela aquí porque FastAPI maneja los archivos fuera del cuerpo JSON.
    """

    language: Optional[str] = Field(
        default=None,
        description="Código de idioma preferido (ej. 'es', 'en-US'). Si no se envía se auto-detecta.",
        examples=["es", "en", "en-US"],
    )

    class Config:
        json_schema_extra = {
            "example": {
                "language": "es",
            }
        }
