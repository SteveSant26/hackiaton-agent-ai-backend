from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from infrastructure.logging import get_logger

from application.use_cases.agent.components.streaming import agent_stream_generator
from application.use_cases.agent import (
    ClearAgentSessionUseCase,
    DeleteAgentSessionUseCase,
    ListAgentMessagesUseCase,
    ListAgentSessionsUseCase,
    SendAgentMessageUseCase,
    UpdateAgentSessionUseCase,
)

from dtos.response.user.user_response import UserBaseResponseDTO
from dtos.request.agent.send_message_request import SendMessageRequestDTO
from dtos.response.agent.message_models import (
    AgentMessageDTO,
    SendMessageResponseDTO,
    SessionItemDTO,
    UpdateSessionRequestDTO,
    UpdateSessionResponseDTO,
    MessageListItemDTO,
)
from infrastructure.db.repositories.agent_repository import BeanieAgentRepository
from infrastructure.dependencies.use_cases.auth_use_cases import (
    get_current_user_from_request_use_case,
)
from infrastructure.dependencies.use_cases.company_use_cases import (
    get_company_by_ruc_use_case,
)
from domain.exceptions import ResourceNotFoundError, BadRequestError


"""Modelos inline anteriores han sido migrados a dtos.request.agent y dtos.response.agent."""


logger = get_logger("routes.agent")
_repo = BeanieAgentRepository()
agent_router = APIRouter(prefix="/agent", tags=["Agent"])


@agent_router.post(
    "/message",
    summary="Enviar mensaje al agente",
    description=(
        "Crea (o continúa) una sesión de chat con el agente conversacional y devuelve la respuesta."
    ),
    response_model=SendMessageResponseDTO,
)
async def send_message(
    payload: SendMessageRequestDTO,
    current_user: UserBaseResponseDTO = Depends(get_current_user_from_request_use_case),
    company_uc=Depends(get_company_by_ruc_use_case),
):
    user_id = current_user.user_id
    logger.info(
        "[POST /agent/message] user_id=%s session_id=%s file_ids=%s",
        user_id,
        payload.session_id,
        payload.file_ids,
    )
    use_case = SendAgentMessageUseCase(_repo, company_profile_uc=company_uc)
    # Dejamos que cualquier DomainException suba; otras excepciones se transforman a BadRequestError
    try:
        result = await use_case.execute(
            user_id=user_id,
            content=payload.content,
            session_id=payload.session_id,
            file_ids=payload.file_ids,
        )
        logger.debug(
            "[POST /agent/message] response session_id=%s tokens=%s",
            getattr(result, "session_id", None) if hasattr(result, "session_id") else getattr(result, "sessionId", None),
            getattr(result, "total_tokens", None) if hasattr(result, "total_tokens") else None,
        )
        return result
    except ResourceNotFoundError:
        raise
    except BadRequestError:
        raise
    except Exception as e:  # pragma: no cover
        raise BadRequestError(str(e)) from e


@agent_router.get(
    "/sessions",
    summary="Listar sesiones del usuario",
    response_model=List[SessionItemDTO],
)
async def list_sessions(
    current_user: UserBaseResponseDTO = Depends(get_current_user_from_request_use_case),
):
    user_id = current_user.user_id
    logger.info("[GET /agent/sessions] user_id=%s", user_id)
    use_case = ListAgentSessionsUseCase(_repo)
    sessions = await use_case.execute(user_id=user_id)
    logger.debug("[GET /agent/sessions] returning %s items", len(sessions))
    return [
        SessionItemDTO(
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
    logger.info(
        "[GET /agent/sessions/%s/meta] user_id=%s", session_id, current_user.user_id
    )
    session = await _repo.get_session(session_id)
    if not session or session.user_id != current_user.user_id:
        raise ResourceNotFoundError("Session not found")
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
    logger.info(
        "[DELETE /agent/sessions/%s] user_id=%s", session_id, current_user.user_id
    )
    use_case = DeleteAgentSessionUseCase(_repo)
    result = await use_case.execute(user_id=user_id, session_id=session_id)
    logger.debug(
        "[DELETE /agent/sessions/%s] deleted=%s", session_id, getattr(result, "success", True)
    )
    return result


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
    logger.info(
        "[POST /agent/sessions/%s/clear] user_id=%s", session_id, current_user.user_id
    )
    use_case = ClearAgentSessionUseCase(_repo)
    result = await use_case.execute(user_id=user_id, session_id=session_id)
    logger.debug(
        "[POST /agent/sessions/%s/clear] cleared=%s", session_id, getattr(result, "success", True)
    )
    return result


"""UpdateSessionRequest / Response y MessageListItem migrados a DTOs externos."""


@agent_router.get(
    "/sessions/{session_id}/messages",
    summary="Listar mensajes de una sesión",
    response_model=List[MessageListItemDTO],
    description="Mensajes en orden cronológico (antiguo -> reciente).",
)
async def list_messages(
    session_id: str,
    current_user: UserBaseResponseDTO = Depends(get_current_user_from_request_use_case),
):
    user_id = current_user.user_id
    logger.info(
        "[GET /agent/sessions/%s/messages] user_id=%s", session_id, current_user.user_id
    )
    use_case = ListAgentMessagesUseCase(_repo)
    messages = await use_case.execute(user_id=user_id, session_id=session_id)
    logger.debug(
        "[GET /agent/sessions/%s/messages] count=%s", session_id, len(messages)
    )
    return [MessageListItemDTO(**m) for m in messages]


@agent_router.patch(
    "/sessions/{session_id}",
    summary="Actualizar resumen de la sesión",
    response_model=UpdateSessionResponseDTO,
    description="Permite reiniciar o sobrescribir el resumen incremental (persona fija en backend).",
)
async def update_session(
    session_id: str,
    payload: UpdateSessionRequestDTO,
    current_user: UserBaseResponseDTO = Depends(get_current_user_from_request_use_case),
):
    user_id = current_user.user_id
    logger.info(
        "[PATCH /agent/sessions/%s] user_id=%s reset_summary=%s", session_id, user_id, payload.reset_summary
    )
    use_case = UpdateAgentSessionUseCase(_repo)
    result = await use_case.execute(
        user_id=user_id,
        session_id=session_id,
        reset_summary=payload.reset_summary,
        summary_override=payload.summary_override,
        title_override=payload.title_override,
    )
    logger.debug(
        "[PATCH /agent/sessions/%s] updated title=%s", session_id, getattr(result, "title", None)
    )
    return result


@agent_router.post(
    "/message/stream",
    summary="Enviar mensaje (streaming SSE)",
)
async def send_message_stream(
    payload: SendMessageRequestDTO,
    current_user: UserBaseResponseDTO = Depends(get_current_user_from_request_use_case),
    company_uc=Depends(get_company_by_ruc_use_case),
):
    user_id = current_user.user_id
    logger.info(
        "[POST /agent/message/stream] user_id=%s session_id=%s", user_id, payload.session_id
    )
    use_case = SendAgentMessageUseCase(_repo, company_profile_uc=company_uc)
    return StreamingResponse(
        agent_stream_generator(payload, user_id, use_case, _repo),
        media_type="text/event-stream",
    )
