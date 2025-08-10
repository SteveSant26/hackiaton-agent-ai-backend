from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class SendMessageRequestDTO(BaseModel):
    """DTO para enviar un mensaje al agente conversacional.

    Si no se envía session_id se crea una nueva sesión automáticamente.
    file_ids deben ser IDs de archivos previamente subidos (imágenes o PDFs) que
    quieras asociar al mensaje del usuario.
    """


    content: str = Field(..., description="Contenido del mensaje del usuario")
    session_id: Optional[str] = Field(
        None, description="ID de sesión existente; si se omite se crea una nueva"
    )
    file_ids: List[str] = Field(
        default_factory=list,
        description="Lista de IDs de archivos (imágenes / PDFs) asociados al mensaje",
    )
    
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "content": "Explica brevemente qué es un balance general.",
                    "session_id": "optional-existing-session-123",
                    "file_ids": ["66b7f8e5b8c8f9a5c1122334"],
                },
                {
                    "content": "Analiza el PDF adjunto y dame un resumen en 5 puntos.",
                    "file_ids": ["66b7f8e5b8c8f9a5c1456789"],
                },
            ]
        }
    )
