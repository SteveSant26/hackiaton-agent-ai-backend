from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional, Literal, Dict, Any, AsyncGenerator
import json
import datetime

from infrastructure.dependencies.use_cases.auth_use_cases import (
    get_current_user_from_request_use_case,
)
from dtos.response.user.user_response import UserBaseResponseDTO
from infrastructure.db.repositories.agent_repository import BeanieAgentRepository
from application.use_cases.agent.send_agent_message_use_case import (
    SendAgentMessageUseCase,
)
from application.use_cases.agent.list_sessions_use_case import ListAgentSessionsUseCase
from application.use_cases.agent.list_messages_use_case import ListAgentMessagesUseCase
from application.use_cases.agent.delete_session_use_case import (
    DeleteAgentSessionUseCase,
)
from application.use_cases.agent.clear_session_use_case import ClearAgentSessionUseCase
from application.use_cases.agent.update_session_use_case import (
    UpdateAgentSessionUseCase,
)


class SendMessageRequest(BaseModel):
    """Payload para enviar un mensaje al agente conversacional.

    Si no se envía session_id se crea una nueva sesión automáticamente.
    file_ids deben ser IDs de archivos previamente subidos (imágenes o PDFs) que
    quieras asociar al mensaje del usuario.
    """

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
        default_factory=list,
        description="Archivos asociados (solo mensajes de usuario)",
    )


class SendMessageResponse(BaseModel):
    session_id: str = Field(..., description="ID de la sesión activa")
    user_message: AgentMessageModel
    agent_message: AgentMessageModel

    model_config = ConfigDict(
        json_schema_extra={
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
        }
    )


class SessionItemModel(BaseModel):
    session_id: str
    title: Optional[str] = Field(None, description="Título descriptivo (futuro)")
    created_at: str
    updated_at: str
    persona: Optional[str] = None
    summary: Optional[str] = None


class MessageListItemModel(AgentMessageModel):
    pass


agent_router = APIRouter(prefix="/agent", tags=["agent"])


# Simple singleton-ish repository instance (could use dependency injection module)
_repo = BeanieAgentRepository()


@agent_router.post(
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
    current_user: UserBaseResponseDTO = Depends(get_current_user_from_request_use_case),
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


@agent_router.get(
    "/sessions",
    summary="Listar sesiones del usuario",
    response_model=List[SessionItemModel],
    description="Devuelve las sesiones activas (no archivadas) ordenadas por última actividad.",
)
async def list_sessions(
    current_user: UserBaseResponseDTO = Depends(get_current_user_from_request_use_case),
):
    user_id = current_user.user_id
    use_case = ListAgentSessionsUseCase(_repo)
    sessions = await use_case.execute(user_id=user_id)
    # Incluir persona/summary si existen (requiere consulta directa, simplificado: ya vienen en entidad si mapper actualizado)
    return [
        SessionItemModel(
            session_id=s.session_id,
            title=s.title,
            created_at=s.created_at.isoformat(),
            updated_at=s.updated_at.isoformat(),
            persona=getattr(s, "persona", None),
            summary=getattr(s, "summary", None),
        )
        for s in sessions
    ]


@agent_router.get("/sessions/{session_id}/meta", response_model=Dict[str, Any])
async def get_session_meta(
    session_id: str,
    current_user: UserBaseResponseDTO = Depends(get_current_user_from_request_use_case),
):
    session = await _repo.get_session(session_id)
    if not session or session.user_id != current_user.user_id:
        raise HTTPException(status_code=404, detail="Session not found")
    return {
        "session_id": session.session_id,
        "persona": getattr(session, "persona", None),
        "summary": getattr(session, "summary", None),
        "updated_at": session.updated_at.isoformat(),
    }


@agent_router.get(
    "/sessions/{session_id}/messages",
    summary="Listar mensajes de una sesión",
    response_model=List[MessageListItemModel],
    description="Mensajes en orden cronológico (antiguo -> reciente).",
)
async def list_messages(
    session_id: str,
    current_user: UserBaseResponseDTO = Depends(get_current_user_from_request_use_case),
):
    user_id = current_user.user_id
    use_case = ListAgentMessagesUseCase(_repo)
    return await use_case.execute(user_id=user_id, session_id=session_id)


@agent_router.delete(
    "/sessions/{session_id}",
    summary="Eliminar una sesión (y sus mensajes)",
    description="Elimina la sesión especificada y todos sus mensajes asociados.",
    responses={
        200: {"description": "Sesión eliminada"},
        401: {"description": "No autenticado"},
    },
)
async def delete_session(
    session_id: str,
    current_user: UserBaseResponseDTO = Depends(get_current_user_from_request_use_case),
):
    user_id = current_user.user_id
    use_case = DeleteAgentSessionUseCase(_repo)
    return await use_case.execute(user_id=user_id, session_id=session_id)


@agent_router.post(
    "/sessions/{session_id}/clear",
    summary="Limpiar mensajes de una sesión",
    description="Borra todos los mensajes pero mantiene la sesión para reutilizarla.",
    responses={200: {"description": "Sesión limpiada"}},
)
async def clear_session(
    session_id: str,
    current_user: UserBaseResponseDTO = Depends(get_current_user_from_request_use_case),
):
    user_id = current_user.user_id
    use_case = ClearAgentSessionUseCase(_repo)
    return await use_case.execute(user_id=user_id, session_id=session_id)


class UpdateSessionRequest(BaseModel):
    persona: Optional[str] = Field(None, description="Nueva persona/system prompt")
    reset_summary: bool = Field(
        False, description="Si true, borra el resumen incremental"
    )
    summary_override: Optional[str] = Field(
        None, description="Forzar un nuevo resumen manual (se recorta a 4000 chars)"
    )


class UpdateSessionResponse(BaseModel):
    session_id: str
    persona: Optional[str]
    summary: Optional[str]
    updated_at: str


@agent_router.patch(
    "/sessions/{session_id}",
    summary="Actualizar persona / resumen de la sesión",
    response_model=UpdateSessionResponse,
    description="Permite ajustar la persona (system prompt) y reiniciar o sobrescribir el resumen incremental.",
)
async def update_session(
    session_id: str,
    payload: UpdateSessionRequest,
    current_user: UserBaseResponseDTO = Depends(get_current_user_from_request_use_case),
):
    user_id = current_user.user_id
    use_case = UpdateAgentSessionUseCase(_repo)
    result = await use_case.execute(
        user_id=user_id,
        session_id=session_id,
        persona=payload.persona,
        reset_summary=payload.reset_summary,
        summary_override=payload.summary_override,
    )
    return result


@agent_router.post(
    "/message/stream",
    summary="Enviar mensaje (streaming SSE)",
    description=(
        "Igual que /agent/message pero devuelve la respuesta del agente en tiempo real usando Server-Sent Events.\n\n"
        "Eventos emitidos (formato SSE estándar):\n"
        "event: start -> data: { event, status }\n"
        "event: user_message -> data: { event, session_id, message }\n"
        "event: responding -> data: { event, delta } (token incremental)\n"
        "event: end -> data: { event, session_id, agent_message }\n"
        "event: error -> data: { event, error }\n\n"
        "Cada 'data:' incluye un JSON que también contiene la clave 'event' para facilitar parsing genérico.\n"
        "La respuesta parcial en 'responding' se entrega token a token únicamente con el delta. El contenido completo solo se envía al final en 'end'."
    ),
    responses={
        200: {"description": "Stream iniciado", "content": {"text/event-stream": {}}},
        400: {"description": "Error de validación"},
        401: {"description": "No autenticado"},
    },
)
async def send_message_stream(
    payload: SendMessageRequest,
    current_user: UserBaseResponseDTO = Depends(get_current_user_from_request_use_case),
):
    """Streaming SSE de la respuesta del agente.

    Reutiliza la lógica de attachments del caso de uso normal. Al finalizar persiste
    el mensaje completo del agente. Si el modelo no soporta streaming, se envía
    una única respuesta final.
    """
    user_id = current_user.user_id
    use_case = SendAgentMessageUseCase(_repo)

    async def event_stream() -> AsyncGenerator[str, None]:
        async for evt in _stream_logic(payload, user_id, use_case):
            yield evt

    async def _stream_logic(
        payload: SendMessageRequest, user_id: str, use_case: SendAgentMessageUseCase
    ):
        from domain.entities.agent.agent_message import AgentMessageEntity
        import datetime as _dt
        from langchain_openai import ChatOpenAI
        from langchain_core.messages import HumanMessage

        def sse(data: Dict[str, Any], event: str) -> str:
            data = {"event": event, **data}
            return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

        yield sse({"status": "starting"}, "start")
        try:
            sid = payload.session_id or _dt.datetime.now(_dt.timezone.utc).strftime(
                "%Y%m%d%H%M%S"
            )
            session = await _repo.get_or_create_session(user_id=user_id, session_id=sid)
            file_ids = payload.file_ids or []
            txt_blocks: List[str] = []
            img_parts: List[Dict[str, Any]] = []
            if file_ids:
                txt_blocks, img_parts = await use_case._collect_attachment_parts(file_ids)  # type: ignore[attr-defined]
            user_msg = AgentMessageEntity(
                message_id=None,
                session_id=session.session_id,
                user_id=user_id,
                role="user",
                content=payload.content,
                created_at=_dt.datetime.now(_dt.timezone.utc),
                file_ids=file_ids,
            )
            user_msg = await _repo.add_message(user_msg)
            yield sse(
                {
                    "session_id": session.session_id,
                    "message": {
                        "id": user_msg.message_id,
                        "role": user_msg.role,
                        "content": user_msg.content,
                        "created_at": user_msg.created_at.isoformat(),
                        "file_ids": user_msg.file_ids,
                    },
                },
                "user_message",
            )
            history = await _repo.list_messages(
                user_id=user_id, session_id=session.session_id, limit=30
            )
            parts = _build_stream_parts(history, txt_blocks, img_parts, payload.content)
            try:
                llm = ChatOpenAI(model=use_case.openai_model, temperature=0.2)  # type: ignore[attr-defined]
            except Exception as e:
                yield sse({"error": f"Modelo no disponible: {e}"}, "error")
                return
            # Inline streaming (previous helper _stream_llm removed to avoid async generator return issues)
            from langchain_core.messages import HumanMessage

            full = ""
            streamed_any = False
            try:
                for chunk in llm.stream([HumanMessage(content=parts)]):  # type: ignore[union-attr]
                    delta = getattr(chunk, "content", None)
                    if not delta:
                        continue
                    streamed_any = True
                    full += delta
                    yield sse({"delta": delta}, "responding")
            except Exception:
                if not streamed_any:
                    try:
                        resp = llm.invoke([HumanMessage(content=parts)])
                        full = getattr(resp, "content", str(resp))
                    except Exception as e2:
                        yield sse({"error": f"Fallo modelo: {e2}"}, "error")
                        full = ""
                        streamed_any = False
            if not streamed_any and not full:
                full = "(respuesta vacía)"
            agent_msg = AgentMessageEntity(
                message_id=None,
                session_id=session.session_id,
                user_id=user_id,
                role="agent",
                content=full,
                created_at=_dt.datetime.now(_dt.timezone.utc),
                file_ids=[],
            )
            agent_msg = await _repo.add_message(agent_msg)
            yield sse(
                {
                    "session_id": session.session_id,
                    "agent_message": {
                        "id": agent_msg.message_id,
                        "role": agent_msg.role,
                        "content": agent_msg.content,
                        "created_at": agent_msg.created_at.isoformat(),
                    },
                },
                "end",
            )
        except HTTPException as he:
            yield sse({"error": he.detail}, "error")
        except Exception as e:  # pragma: no cover
            yield sse({"error": str(e)}, "error")

    def _build_stream_parts(
        history, txt_blocks, img_parts, user_content: str
    ) -> List[Dict[str, Any]]:
        hist_text = "\n".join([f"{m.role.upper()}: {m.content}" for m in history[-15:]])
        parts: List[Dict[str, Any]] = []
        if hist_text:
            parts.append({"type": "text", "text": "Historial reciente:\n" + hist_text})
        if txt_blocks:
            parts.append(
                {
                    "type": "text",
                    "text": "Contexto de archivos adjuntos:\n"
                    + "\n\n".join(txt_blocks),
                }
            )
        parts.append({"type": "text", "text": user_content})
        parts.extend(img_parts)
        return parts

    return StreamingResponse(event_stream(), media_type="text/event-stream")
