from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class AgentMessageDTO(BaseModel):
    id: str = Field(..., description="ID interno del mensaje")
    role: Literal["user", "agent"] = Field(..., description="Rol del emisor")
    content: str = Field(..., description="Texto del mensaje")
    created_at: str = Field(..., description="Fecha/hora en ISO 8601")
    file_ids: List[str] = Field(
        default_factory=list,
        description="Archivos asociados (solo mensajes de usuario)",
    )


class SendMessageResponseDTO(BaseModel):
    session_id: str = Field(..., description="ID de la sesión activa")
    title: str = Field(
        "", description="Título corto de la sesión (puede autogenerarse)"
    )
    user_message: AgentMessageDTO
    agent_message: AgentMessageDTO

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "session_id": "b1c2d3e4f5",
                "title": "Balance general – explicación",
                "user_message": {
                    "id": "6701aa...",
                    "role": "user",
                    "content": "Hola agente, resume el documento adjunto",
                    "created_at": "2025-08-08T12:34:56Z",
                    "file_ids": ["66b7f8e5b8c8f9a5c1456789"],
                },
                "agent_message": {
                    "id": "6701ab...",
                    "role": "agent",
                    "content": "Resumen: 1) ... 2) ... 3) ...",
                    "created_at": "2025-08-08T12:34:57Z",
                    "file_ids": [],
                },
            }
        }
    )


class SessionItemDTO(BaseModel):
    session_id: str
    user_id: str
    title: str
    created_at: str
    updated_at: str
    summary: Optional[str] = None

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "session_id": "abc123",
                "user_id": "64fa1e...",
                "title": "Análisis inicial",
                "created_at": "2025-08-08T12:30:00Z",
                "updated_at": "2025-08-08T12:45:10Z",
                "summary": "Resumen incremental de la conversación...",
            }
        }
    )


class UpdateSessionRequestDTO(BaseModel):
    reset_summary: bool = Field(
        False, description="Si true, borra el resumen incremental"
    )
    summary_override: Optional[str] = Field(
        None, description="Forzar un nuevo resumen manual (se recorta a 4000 chars)"
    )
    title_override: Optional[str] = Field(
        None, description="Renombrar el título de la sesión (máx ~60 chars)"
    )


class UpdateSessionResponseDTO(BaseModel):
    session_id: str
    summary: Optional[str]
    title: Optional[str]
    updated_at: str


class MessageListItemDTO(BaseModel):
    id: str
    role: Literal["user", "agent"]
    content: str
    created_at: str
    file_ids: List[str]
