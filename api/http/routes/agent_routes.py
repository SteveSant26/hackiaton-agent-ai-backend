from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional, Literal
import datetime

from infrastructure.dependencies.use_cases.auth_use_cases import (
    get_current_user_from_request_use_case,
)
from dtos.response.user.user_response import UserBaseResponseDTO
from infrastructure.db.repositories.agent_repository import BeanieAgentRepository
from application.use_cases.agent.send_agent_message_use_case import SendAgentMessageUseCase
from application.use_cases.agent.list_sessions_use_case import ListAgentSessionsUseCase
from application.use_cases.agent.list_messages_use_case import ListAgentMessagesUseCase
from application.use_cases.agent.delete_session_use_case import DeleteAgentSessionUseCase
from application.use_cases.agent.clear_session_use_case import ClearAgentSessionUseCase


class SendMessageRequest(BaseModel):
    """Payload para enviar un mensaje al agente conversacional.

    Si no se envía session_id se crea una nueva sesión automáticamente.
    file_ids deben ser IDs de archivos previamente subidos (imágenes o PDFs) que
    quieras asociar al mensaje del usuario.
    """

    model_config = ConfigDict(json_schema_extra={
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
    })

    content: str = Field(..., description="Contenido del mensaje del usuario")
    session_id: Optional[str] = Field(
        None, description="ID de sesión existente; si se omite se crea una nueva"
    )
    file_ids: List[str] = Field(
        default_factory=list,
        description="Lista de IDs de archivos (imágenes / PDFs) asociados al mensaje",
    )


class AgentMessageModel(BaseModel):
    id: str = Field(..., description="ID interno del mensaje")
    role: Literal["user", "agent"] = Field(..., description="Rol del emisor")
    content: str = Field(..., description="Texto del mensaje")
    created_at: str = Field(..., description="Fecha/hora en ISO 8601")
    file_ids: List[str] = Field(
        default_factory=list, description="Archivos asociados (solo mensajes de usuario)"
    )


class SendMessageResponse(BaseModel):
    session_id: str = Field(..., description="ID de la sesión activa")
    user_message: AgentMessageModel
    agent_message: AgentMessageModel

    model_config = ConfigDict(json_schema_extra={
        "example": {
            "session_id": "b1c2d3e4f5",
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
    })


class SessionItemModel(BaseModel):
    session_id: str
    title: Optional[str] = Field(None, description="Título descriptivo (futuro)")
    created_at: str
    updated_at: str


class MessageListItemModel(AgentMessageModel):
    pass


router = APIRouter(prefix="/agent", tags=["agent"])


# Simple singleton-ish repository instance (could use dependency injection module)
_repo = BeanieAgentRepository()


@router.post(
    "/message",
    summary="Enviar mensaje al agente",
    description=(
        "Crea (o continúa) una sesión de chat con el agente conversacional. "
        "Devuelve el mensaje del usuario y la respuesta generada por el modelo."
    ),
    response_model=SendMessageResponse,
    responses={
        200: {"description": "Intercambio completado"},
        400: {"description": "Error de validación o LLM"},
        401: {"description": "No autenticado"},
    },
)
async def send_message(
    payload: SendMessageRequest,
    current_user: UserBaseResponseDTO = Depends(
        get_current_user_from_request_use_case
    ),
):
    user_id = current_user.user_id
    use_case = SendAgentMessageUseCase(_repo)
    try:
        result = await use_case.execute(
            user_id=user_id,
            content=payload.content,
            session_id=payload.session_id,
            file_ids=payload.file_ids,
        )
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get(
    "/sessions",
    summary="Listar sesiones del usuario",
    response_model=List[SessionItemModel],
    description="Devuelve las sesiones activas (no archivadas) ordenadas por última actividad.",
)
async def list_sessions(
    current_user: UserBaseResponseDTO = Depends(
        get_current_user_from_request_use_case
    ),
):
    user_id = current_user.user_id
    use_case = ListAgentSessionsUseCase(_repo)
    return await use_case.execute(user_id=user_id)


@router.get(
    "/sessions/{session_id}/messages",
    summary="Listar mensajes de una sesión",
    response_model=List[MessageListItemModel],
    description="Mensajes en orden cronológico (antiguo -> reciente).",
)
async def list_messages(
    session_id: str,
    current_user: UserBaseResponseDTO = Depends(
        get_current_user_from_request_use_case
    ),
):
    user_id = current_user.user_id
    use_case = ListAgentMessagesUseCase(_repo)
    return await use_case.execute(user_id=user_id, session_id=session_id)


@router.delete(
    "/sessions/{session_id}",
    summary="Eliminar una sesión (y sus mensajes)",
    description="Elimina la sesión especificada y todos sus mensajes asociados.",
    responses={200: {"description": "Sesión eliminada"}, 401: {"description": "No autenticado"}},
)
async def delete_session(
    session_id: str,
    current_user: UserBaseResponseDTO = Depends(
        get_current_user_from_request_use_case
    ),
):
    user_id = current_user.user_id
    use_case = DeleteAgentSessionUseCase(_repo)
    return await use_case.execute(user_id=user_id, session_id=session_id)


@router.post(
    "/sessions/{session_id}/clear",
    summary="Limpiar mensajes de una sesión",
    description="Borra todos los mensajes pero mantiene la sesión para reutilizarla.",
    responses={200: {"description": "Sesión limpiada"}},
)
async def clear_session(
    session_id: str,
    current_user: UserBaseResponseDTO = Depends(
        get_current_user_from_request_use_case
    ),
):
    user_id = current_user.user_id
    use_case = ClearAgentSessionUseCase(_repo)
    return await use_case.execute(user_id=user_id, session_id=session_id)
