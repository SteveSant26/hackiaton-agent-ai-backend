from __future__ import annotations

import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import StreamingResponse

from api.http.common import (
    PaginationParams,
    SortParams,
    get_pagination_params,
    get_sort_params,
)
from api.http.common.response_utils import create_paginated_response
from application.use_cases.agent import (
    ClearAgentSessionUseCase,
    DeleteAgentSessionUseCase,
    ListAgentMessagesUseCase,
    ListAgentSessionsUseCase,
    SendAgentMessageUseCase,
    UpdateAgentSessionUseCase,
)
from application.use_cases.agent.components.streaming import agent_stream_generator
from infrastructure.dependencies.llm import get_llm_factory
from domain.exceptions import BadRequestError, ResourceNotFoundError
from domain.repositories.agent_repository import IAgentRepository
from dtos.common import PaginatedResponseDTO
from dtos.request.agent.send_message_request import SendMessageRequestDTO
from dtos.response.agent.message_models import (
    MessageListItemDTO,
    SendMessageResponseDTO,
    SessionItemDTO,
    UpdateSessionRequestDTO,
    UpdateSessionResponseDTO,
)
from dtos.response.user.user_response import UserBaseResponseDTO
from infrastructure.dependencies.repositories.agent_repos import get_agent_repository
from infrastructure.dependencies.use_cases.agent_use_cases import (
    get_clear_agent_session_use_case,
    get_delete_agent_session_use_case,
    get_list_agent_messages_use_case,
    get_list_agent_sessions_use_case,
    get_send_agent_message_use_case,
    get_update_agent_session_use_case,
    get_analyze_session_companies_use_case,
)
from infrastructure.dependencies.use_cases.auth_use_cases import (
    get_current_user_from_request_use_case,
)

from infrastructure.logging import get_logger

logger = get_logger("routes.agent")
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
    use_case: SendAgentMessageUseCase = Depends(get_send_agent_message_use_case),
):
    user_id = current_user.user_id
    logger.info(
        "[POST /agent/message] user_id=%s session_id=%s file_ids=%s",
        user_id,
        payload.session_id,
        payload.file_ids,
    )
    result = await use_case.execute(user_id=user_id, payload=payload)
    logger.debug(
        "[POST /agent/message] response session_id=%s",
        result.session_id,
    )
    return result


@agent_router.get(
    "/sessions",
    summary="Listar sesiones del usuario",
    response_model=PaginatedResponseDTO[SessionItemDTO],
)
async def list_sessions(
    request: Request,
    response: Response,
    pagination: PaginationParams = Depends(get_pagination_params),
    sort_params: SortParams = Depends(get_sort_params),
    search: Optional[str] = Query(None, description="Buscar por título/resumen"),
    current_user: UserBaseResponseDTO = Depends(get_current_user_from_request_use_case),
    use_case: ListAgentSessionsUseCase = Depends(get_list_agent_sessions_use_case),
):
    # Agregar caché HTTP para reducir requests innecesarios
    response.headers["Cache-Control"] = "private, max-age=30"  # 30 segundos de caché
    
    user_id = current_user.user_id
    logger.info("[GET /agent/sessions] user_id=%s", user_id)
    sessions = await use_case.execute(user_id=user_id)
    # Filtro por búsqueda (título/resumen)
    if search:
        needle = search.casefold()
        sessions = [
            s
            for s in sessions
            if (s.title or "").casefold().find(needle) >= 0
            or (getattr(s, "summary", "") or "").casefold().find(needle) >= 0
        ]
    # Orden
    sort_by = sort_params.sort_by or "updated_at"
    reverse = (sort_params.sort_order or "desc") == "desc"

    def _sort_key(s):
        try:
            if sort_by == "title":
                return (s.title or "").casefold()
            if sort_by == "created_at":
                return s.created_at or datetime.datetime.min
            # default updated_at
            return s.updated_at or datetime.datetime.min
        except Exception:
            return ""

    try:
        sessions = sorted(sessions, key=_sort_key, reverse=reverse)
    except Exception:
        logger.debug(
            "[GET /agent/sessions] sort falló, devolviendo sin ordenar",
            exc_info=True,
        )
    total = len(sessions)
    start = pagination.offset
    end = start + pagination.limit
    page_items = sessions[start:end]
    items = [
        SessionItemDTO(
            session_id=s.session_id,
            user_id=s.user_id,
            title=s.title or "",
            created_at=s.created_at.isoformat(),
            updated_at=s.updated_at.isoformat(),
            summary=getattr(s, "summary", None),
        )
        for s in page_items
    ]
    logger.debug(
        "[GET /agent/sessions] returning %s items (total=%s)", len(items), total
    )
    return create_paginated_response(
        items=items, total_count=total, pagination=pagination, request=request
    )


@agent_router.get(
    "/sessions/{session_id}/companies/analysis",
    summary="Análisis consolidado de compañías mencionadas en la sesión",
    description=(
        "Detecta RUCs mencionados en los mensajes de la sesión, genera dashboard + insights por cada empresa y un meta-resumen comparativo."
    ),
)
async def analyze_session_companies(
    session_id: str,
    current_user: UserBaseResponseDTO = Depends(get_current_user_from_request_use_case),
    use_case=Depends(get_analyze_session_companies_use_case),
):
    logger.info(
        "[GET /agent/sessions/%s/companies/analysis] user_id=%s",
        session_id,
        current_user.user_id,
    )
    result = await use_case.execute(user_id=current_user.user_id, session_id=session_id)
    return result


@agent_router.get("/sessions/{session_id}/meta", response_model=Dict[str, Any])
async def get_session_meta(
    session_id: str,
    current_user: UserBaseResponseDTO = Depends(get_current_user_from_request_use_case),
    repo: IAgentRepository = Depends(get_agent_repository),
    llm_factory=Depends(get_llm_factory),
):
    logger.info(
        "[GET /agent/sessions/%s/meta] user_id=%s", session_id, current_user.user_id
    )
    # get_session es método auxiliar específico de implementación; usar duck typing
    if not hasattr(repo, "get_session"):
        raise ResourceNotFoundError("Session not found")
    session = await getattr(repo, "get_session")(session_id)  # type: ignore[arg-type]
    if not session or session.user_id != current_user.user_id:
        raise ResourceNotFoundError("Session not found")
    return {
        "session_id": session.session_id,
        "user_id": session.user_id,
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
    use_case: DeleteAgentSessionUseCase = Depends(get_delete_agent_session_use_case),
):
    user_id = current_user.user_id
    logger.info(
        "[DELETE /agent/sessions/%s] user_id=%s", session_id, current_user.user_id
    )
    result = await use_case.execute(user_id=user_id, session_id=session_id)
    logger.debug(
        "[DELETE /agent/sessions/%s] deleted=%s",
        session_id,
        getattr(result, "success", True),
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
    use_case: ClearAgentSessionUseCase = Depends(get_clear_agent_session_use_case),
):
    user_id = current_user.user_id
    logger.info(
        "[POST /agent/sessions/%s/clear] user_id=%s", session_id, current_user.user_id
    )
    result = await use_case.execute(user_id=user_id, session_id=session_id)
    logger.debug(
        "[POST /agent/sessions/%s/clear] cleared=%s",
        session_id,
        getattr(result, "success", True),
    )
    return result


@agent_router.get(
    "/sessions/{session_id}/messages",
    summary="Listar mensajes de una sesión",
    response_model=PaginatedResponseDTO[MessageListItemDTO],
    description="Mensajes en orden cronológico (antiguo -> reciente).",
)
async def list_messages(
    session_id: str,
    request: Request,
    pagination: PaginationParams = Depends(get_pagination_params),
    sort_params: SortParams = Depends(get_sort_params),
    search: Optional[str] = Query(None, description="Buscar por contenido del mensaje"),
    current_user: UserBaseResponseDTO = Depends(get_current_user_from_request_use_case),
    use_case: ListAgentMessagesUseCase = Depends(get_list_agent_messages_use_case),
):
    user_id = current_user.user_id
    logger.info(
        "[GET /agent/sessions/%s/messages] user_id=%s", session_id, current_user.user_id
    )
    # Obtener sólo lo necesario para la página actual
    fetch_upto = pagination.offset + pagination.limit
    raw = await use_case.execute(
        user_id=user_id, session_id=session_id, limit=max(fetch_upto, pagination.limit)
    )
    # Filtrar por búsqueda
    if search:
        needle = search.casefold()
        raw = [m for m in raw if (m.get("content") or "").casefold().find(needle) >= 0]

    # Orden por fecha
    def parse_dt(v: str):
        try:
            return datetime.datetime.fromisoformat(v)
        except Exception:
            return datetime.datetime.min

    if (sort_params.sort_by or "created_at") == "created_at":
        desc = (sort_params.sort_order or "asc") == "desc"
        try:
            raw = sorted(
                raw, key=lambda m: parse_dt(m.get("created_at", "")), reverse=desc
            )
        except Exception:
            logger.debug(
                "[GET /agent/sessions/%s/messages] sort falló, devolviendo sin ordenar",
                session_id,
                exc_info=True,
            )
    total = len(raw)
    page_raw = raw[pagination.offset : pagination.offset + pagination.limit]
    items = [MessageListItemDTO(**m) for m in page_raw]
    logger.debug(
        "[GET /agent/sessions/%s/messages] returning %s (total=%s)",
        session_id,
        len(items),
        total,
    )
    return create_paginated_response(
        items=items, total_count=total, pagination=pagination, request=request
    )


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
    use_case: UpdateAgentSessionUseCase = Depends(get_update_agent_session_use_case),
):
    user_id = current_user.user_id
    logger.info(
        "[PATCH /agent/sessions/%s] user_id=%s reset_summary=%s",
        session_id,
        user_id,
        payload.reset_summary,
    )
    result = await use_case.execute(
        user_id=user_id,
        session_id=session_id,
        reset_summary=payload.reset_summary,
        summary_override=payload.summary_override,
        title_override=payload.title_override,
    )
    logger.debug(
        "[PATCH /agent/sessions/%s] updated title=%s",
        session_id,
        getattr(result, "title", None),
    )
    return result


@agent_router.post(
    "/message/stream",
    summary="Enviar mensaje (streaming SSE)",
)
async def send_message_stream(
    payload: SendMessageRequestDTO,
    current_user: UserBaseResponseDTO = Depends(get_current_user_from_request_use_case),
    use_case: SendAgentMessageUseCase = Depends(get_send_agent_message_use_case),
    repo: IAgentRepository = Depends(get_agent_repository),
    llm_factory=Depends(get_llm_factory),
):
    user_id = current_user.user_id
    logger.info(
        "[POST /agent/message/stream] user_id=%s session_id=%s",
        user_id,
        payload.session_id,
    )
    return StreamingResponse(
        agent_stream_generator(payload, user_id, use_case, repo, llm_factory),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            # Deshabilitar buffering en proxies/servidores intermedios
            "X-Accel-Buffering": "no",
            # Mantener viva la conexión para SSE
            "Connection": "keep-alive",
        },
    )
