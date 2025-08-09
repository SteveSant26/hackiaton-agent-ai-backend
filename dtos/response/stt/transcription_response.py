from pydantic import BaseModel, Field


class TranscriptionResponseDTO(BaseModel):
    """Respuesta de transcripción de audio a texto."""

    transcript: str = Field(..., description="Texto transcrito del audio")

    class Config:
        json_schema_extra = {
            "example": {
                "transcript": "Hola, esto es una prueba de transcripción."}
        }
