from __future__ import annotations

import json
from typing import Any, AsyncGenerator, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from application.use_cases.agent.clear_session_use_case import (
    ClearAgentSessionUseCase,
)
from application.use_cases.agent.delete_session_use_case import (
    DeleteAgentSessionUseCase,
)
from application.use_cases.agent.list_messages_use_case import (
    ListAgentMessagesUseCase,
)
from application.use_cases.agent.list_sessions_use_case import (
    ListAgentSessionsUseCase,
)
from application.use_cases.agent.send_agent_message_use_case import (
    SendAgentMessageUseCase,
)
from application.use_cases.agent.update_session_use_case import (
    UpdateAgentSessionUseCase,
)
from dtos.response.user.user_response import UserBaseResponseDTO
from infrastructure.db.repositories.agent_repository import BeanieAgentRepository
from infrastructure.dependencies.use_cases.auth_use_cases import (
    get_current_user_from_request_use_case,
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
    title: str
    created_at: str
    updated_at: str
    summary: Optional[str] = None

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "session_id": "abc123",
                "title": "Análisis inicial",
                "created_at": "2025-08-08T12:30:00Z",
                "updated_at": "2025-08-08T12:45:10Z",
                "summary": "Resumen incremental de la conversación...",
            }
        }
    )

_repo = BeanieAgentRepository()

agent_router = APIRouter(prefix="/agent", tags=["agent"])
@agent_router.post(
    "/message",
    summary="Enviar mensaje al agente",
    description=(
        "Crea (o continúa) una sesión de chat con el agente conversacional y devuelve la respuesta."
    ),
    response_model=SendMessageResponse,
)
async def send_message(
    payload: SendMessageRequest,
    current_user: UserBaseResponseDTO = Depends(get_current_user_from_request_use_case),
):
    user_id = current_user.user_id
    use_case = SendAgentMessageUseCase(_repo)
    try:
        return await use_case.execute(
            user_id=user_id,
            content=payload.content,
            session_id=payload.session_id,
            file_ids=payload.file_ids,
        )
    except Exception as e:  # pragma: no cover
        raise HTTPException(status_code=400, detail=str(e))
@agent_router.get(
    "/sessions",
    summary="Listar sesiones del usuario",
    response_model=List[SessionItemModel],
)
async def list_sessions(
    current_user: UserBaseResponseDTO = Depends(get_current_user_from_request_use_case),
):
    user_id = current_user.user_id
    use_case = ListAgentSessionsUseCase(_repo)
    sessions = await use_case.execute(user_id=user_id)
    return [
        SessionItemModel(
            session_id=s.session_id,
            title=s.title or "",
            created_at=s.created_at.isoformat(),
            updated_at=s.updated_at.isoformat(),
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
        "summary": getattr(session, "summary", None),
        "updated_at": session.updated_at.isoformat(),
    }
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
    reset_summary: bool = Field(False, description="Si true, borra el resumen incremental")
    summary_override: Optional[str] = Field(
        None, description="Forzar un nuevo resumen manual (se recorta a 4000 chars)"
    )
class UpdateSessionResponse(BaseModel):
    session_id: str
    summary: Optional[str]
    updated_at: str


class MessageListItemModel(BaseModel):
    id: str
    role: Literal["user", "agent"]
    content: str
    created_at: str
    file_ids: List[str]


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
    messages = await use_case.execute(user_id=user_id, session_id=session_id)
    return [MessageListItemModel(**m) for m in messages]
@agent_router.patch(
    "/sessions/{session_id}",
    summary="Actualizar resumen de la sesión",
    response_model=UpdateSessionResponse,
    description="Permite reiniciar o sobrescribir el resumen incremental (persona fija en backend).",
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
        reset_summary=payload.reset_summary,
        summary_override=payload.summary_override,
    )
    return result
@agent_router.post(
    "/message/stream",
    summary="Enviar mensaje (streaming SSE)",
)
async def send_message_stream(
    payload: SendMessageRequest,
    current_user: UserBaseResponseDTO = Depends(get_current_user_from_request_use_case),
):
    user_id = current_user.user_id
    use_case = SendAgentMessageUseCase(_repo)
    return StreamingResponse(
        _agent_stream_generator(payload, user_id, use_case),
        media_type="text/event-stream",
    )
def _sse(data: Dict[str, Any], event: str) -> str:
    data = {"event": event, **data}
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
import datetime as _dt
from domain.entities.agent.agent_message import AgentMessageEntity
from langchain_core.messages import HumanMessage
from langchain_openai import ChatOpenAI
from infrastructure.core.settings_config import settings as _settings


async def _prepare_session_and_user_message(
    payload: SendMessageRequest, user_id: str, use_case: SendAgentMessageUseCase
):
    sid = payload.session_id or _dt.datetime.now(_dt.timezone.utc).strftime("%Y%m%d%H%M%S")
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
    return session, user_msg, txt_blocks, img_parts


def _build_llm_parts(
    session, payload: SendMessageRequest, txt_blocks, img_parts, history
):  # type: ignore[no-untyped-def]
    persona = _settings.agent_settings.default_persona
    summary_text = getattr(session, "summary", None) or ""
    return _build_stream_parts_simple(
        history, txt_blocks, img_parts, payload.content, persona, summary_text
    )


def _init_llm(use_case: SendAgentMessageUseCase):
    return ChatOpenAI(model=use_case.openai_model, temperature=0.2)  # type: ignore[attr-defined]


def _stream_or_fallback(llm, parts):  # type: ignore[no-untyped-def]
    full = ""
    streamed_any = False
    try:
        for chunk in llm.stream([HumanMessage(content=parts)]):  # type: ignore[union-attr]
            delta = getattr(chunk, "content", None)
            if not delta:
                continue
            streamed_any = True
            full += delta
            yield True, delta
    except Exception:  # pragma: no cover
        if not streamed_any:
            try:
                resp = llm.invoke([HumanMessage(content=parts)])  # type: ignore[arg-type]
                full = getattr(resp, "content", str(resp))
            except Exception as e2:
                yield False, f"Fallo modelo: {e2}"
                return
    yield False, full or "(respuesta vacía)"


async def _persist_agent_response(session, user_id: str, content: str):  # type: ignore[no-untyped-def]
    agent_msg = AgentMessageEntity(
        message_id=None,
        session_id=session.session_id,
        user_id=user_id,
        role="agent",
        content=content,
        created_at=_dt.datetime.now(_dt.timezone.utc),
        file_ids=[],
    )
    return await _repo.add_message(agent_msg)


async def _agent_stream_generator(
    payload: SendMessageRequest, user_id: str, use_case: SendAgentMessageUseCase
) -> AsyncGenerator[str, None]:
    yield _sse({"status": "starting"}, "start")
    try:
        session, user_msg, txt_blocks, img_parts = await _prepare_session_and_user_message(
            payload, user_id, use_case
        )
        yield _sse(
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
            user_id=user_id, session_id=session.session_id, limit=60
        )
        parts = _build_llm_parts(session, payload, txt_blocks, img_parts, history)
        try:
            llm = _init_llm(use_case)
        except Exception as e:  # pragma: no cover
            yield _sse({"error": f"Modelo no disponible: {e}"}, "error")
            return
        collected = ""
        for streaming, chunk in _stream_or_fallback(llm, parts):
            if streaming:
                collected += chunk
                yield _sse({"delta": chunk}, "responding")
            else:
                if chunk.startswith("Fallo modelo:"):
                    yield _sse({"error": chunk}, "error")
                    collected = ""
                else:
                    collected = chunk or collected
        agent_msg = await _persist_agent_response(session, user_id, collected)
        yield _sse(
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
        yield _sse({"error": he.detail}, "error")
    except Exception as e:  # pragma: no cover
        yield _sse({"error": str(e)}, "error")
def _build_stream_parts_simple(  # noqa: C901 - prompt assembly
    history,
    txt_blocks,
    img_parts,
    user_content: str,
    persona: str,
    summary_text: str,
) -> List[Dict[str, Any]]:
    last_k = 18
    hist_lines = []
    for m in history[-last_k:]:
        content = (m.content or "").replace("\n", " ").strip()
        if len(content) > 280:
            content = content[:265] + "... (recortado)"
        hist_lines.append(f"{m.role}: {content}")
    parts: List[Dict[str, Any]] = []
    instructions = (
        "[Instrucciones]\nTienes fragmentos de documentos ya extraídos como texto plano. "
        "No respondas que no puedes ver/abrir archivos. Usa el texto dado para responder o resumir. "
        "Si falta información específica, pide clarificación concreta."
    )
    parts.append({"type": "text", "text": instructions})
    parts.append({"type": "text", "text": f"[Persona]\n{persona}"})
    if summary_text:
        parts.append({"type": "text", "text": f"[Resumen previo]\n{summary_text}"})
    if hist_lines:
        parts.append({"type": "text", "text": "[Historial reciente]\n" + "\n".join(hist_lines)})
    if txt_blocks:
        parts.append({"type": "text", "text": "Contexto de archivos adjuntos:\n" + "\n\n".join(txt_blocks)})
    parts.append({"type": "text", "text": user_content})
    parts.extend(img_parts)
    return parts
