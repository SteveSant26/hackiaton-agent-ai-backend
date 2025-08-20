from __future__ import annotations

import datetime as _dt
from typing import Any, AsyncGenerator, Dict, List, Any

import json

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from domain.interfaces.llm import IChatLLMFactory

from application.use_cases.agent.components.prompt_builder import build_llm_parts
from application.use_cases.agent.components import (
    resolve_persona_and_summary,
    gather_attachments,
)
from application.use_cases.agent.send_agent_message_use_case import (
    SendAgentMessageUseCase,
)
from domain.entities.agent.agent_message import AgentMessageEntity
from domain.enums.conversation_roles import ConversationRole
from domain.exceptions import ResourceNotFoundError
from domain.repositories.agent_repository import IAgentRepository
from dtos.request.agent.send_message_request import SendMessageRequestDTO
from infrastructure.core.settings_config import settings


def sse_event(data: Dict[str, Any], event: str) -> str:
    """Formatea un evento SSE similar al usado previamente en rutas.

    Mantiene compatibilidad: 'event: <tipo>' seguido de JSON en 'data:'.
    """

    payload = {"event": event, **data}
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


async def _prepare_session_and_user_message(
    payload: SendMessageRequestDTO,
    user_id: str,
    use_case: SendAgentMessageUseCase,
    repo: IAgentRepository,
):
    """Obtiene/crea sesión y persiste mensaje de usuario.

    También procesa adjuntos usando el mismo gather_attachments que el use case principal
    para evitar duplicar lógica interna (indexación, imágenes, etc.).
    """
    # Reutiliza o crea un UUID estándar para evitar colisiones y mantener consistencia con el use case principal
    import uuid as _uuid
    sid = payload.session_id or _uuid.uuid4().hex
    session = await repo.get_or_create_session(user_id=user_id, session_id=sid)
    file_ids = payload.file_ids or []
    txt_blocks: List[str] = []
    img_parts: List[Dict[str, Any]] = []
    if file_ids:
        # Reutiliza servicios internos del use case (no se expone API pública aún)
        try:
            txt_blocks, img_parts = await gather_attachments(
                use_case.logger,
                use_case._attachments_service,  # type: ignore[attr-defined]
                use_case._vector_aug,  # type: ignore[attr-defined]
                sid,
                user_id,
                file_ids,
                lambda u, f: use_case._user_owns_file(u, f),  # type: ignore[attr-defined]
            )
        except Exception:  # pragma: no cover - fallback silencioso
            txt_blocks, img_parts = [], []
    user_msg = AgentMessageEntity(
        message_id=None,
        session_id=session.session_id,
        user_id=user_id,
        role=ConversationRole.USER,
        content=payload.content,
        created_at=_dt.datetime.now(_dt.timezone.utc),
        file_ids=file_ids,
    )
    user_msg = await repo.add_message(user_msg)
    return session, user_msg, txt_blocks, img_parts


def _parts_to_stream_messages(
    *,
    parts: List[Dict[str, Any]],
    history: List[AgentMessageEntity],
) -> List[Any]:  # noqa: ANN401 - mezcla de tipos de mensajes
    """Convierte parts (prompt_builder) + history a lista de mensajes LangChain.

    Mantiene un único SystemMessage con concatenación de bloques de contexto y un
    HumanMessage final que incluye texto + imágenes (si existen) para soportar visión.
    """
    system_blocks: List[str] = []
    image_parts: List[Dict[str, Any]] = []
    # Nota: todos los bloques de tipo "text" salvo el último se consideran contexto del sistema.
    for p in parts[:-1]:
        if p.get("type") == "text":
            system_blocks.append(p.get("text", ""))
        else:  # imágenes mezcladas antes del último user prompt (caso raro)
            image_parts.append(p)
    last = parts[-1]
    # Contenido del mensaje de usuario final (texto + imágenes). Tipado flexible.
    user_content_list: List[dict[str, Any] | str] = []
    if last.get("type") == "text":
        user_content_list.append({"type": "text", "text": last.get("text", "")})
    else:
        # improbable, pero preservamos
        user_content_list.append(last)  # type: ignore[arg-type]
    # Añadir imágenes que estén al final del array parts (imagen después del texto)
    trailing_images = [p for p in parts if p.get("type") != "text"]
    if trailing_images:
        image_parts.extend(trailing_images)
    # Unificar evitando duplicados simples (por id/url)
    seen = set()
    final_images: List[Dict[str, Any]] = []
    for img in image_parts:
        marker = str(img)
        if marker in seen:
            continue
        seen.add(marker)
        final_images.append(img)
    user_content_list.extend(final_images)
    stream_messages: List[Any] = [SystemMessage(content="\n\n".join(system_blocks))]
    for m in history:
        if m.role == ConversationRole.USER:
            stream_messages.append(HumanMessage(content=m.content))
        else:
            stream_messages.append(AIMessage(content=m.content))
    # Lista heterogénea (texto + dicts con imágenes) aceptada por LangChain
    stream_messages.append(HumanMessage(content=user_content_list))  # type: ignore[arg-type]
    return stream_messages


async def agent_stream_generator(
    payload: SendMessageRequestDTO,
    user_id: str,
    use_case: SendAgentMessageUseCase,
    repo: IAgentRepository,
    llm_factory: IChatLLMFactory,
) -> AsyncGenerator[str, None]:
    yield sse_event({"status": "starting"}, "start")
    try:
        session, user_msg, txt_blocks, img_parts = (
            await _prepare_session_and_user_message(payload, user_id, use_case, repo)
        )
        yield sse_event(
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
        history = await repo.list_messages(
            user_id=user_id, session_id=session.session_id, limit=None
        )
        # Resolver persona y summary reutilizando lógica central (fallback interno si falla)
        try:
            persona, summary_text = resolve_persona_and_summary(session)
        except Exception:  # pragma: no cover
            persona, summary_text = ("", getattr(session, "summary", None) or "")
        enrichment_blocks: List[str] = []
        try:
            enrichment_blocks = await use_case._maybe_enrich_company(payload.content)  # type: ignore[attr-defined]
        except Exception:
            enrichment_blocks = []
        parts = build_llm_parts(
            persona=persona,
            summary_text=summary_text,
            history=history,
            agent_cfg=settings.agent_settings,
            attachments_text_blocks=enrichment_blocks + txt_blocks,
            attachments_image_parts=img_parts,
            user_content=payload.content,
        )
        try:
            llm = llm_factory.create(
                model=use_case.openai_model,  # type: ignore[attr-defined]
                temperature=settings.agent_settings.temperature,
            )
        except Exception as e:  # pragma: no cover
            yield sse_event({"error": f"Modelo no disponible: {e}"}, "error")
            return
        collected = ""
        try:
            stream_messages = _parts_to_stream_messages(parts=parts, history=history)
            for chunk in llm.stream(stream_messages):  # type: ignore[arg-type]
                delta = getattr(chunk, "content", None)
                if not delta:
                    continue
                collected += delta
                yield sse_event({"delta": delta}, "responding")
        except Exception as e:  # pragma: no cover
            yield sse_event({"error": f"Fallo modelo: {e}"}, "error")
            collected = ""
        agent_msg = AgentMessageEntity(
            message_id=None,
            session_id=session.session_id,
            user_id=user_id,
            role=ConversationRole.AGENT,
            content=collected or "(respuesta vacía)",
            created_at=_dt.datetime.now(_dt.timezone.utc),
            file_ids=[],
        )
        agent_msg = await repo.add_message(agent_msg)
        yield sse_event(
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
    except ResourceNotFoundError as he:
        yield sse_event({"error": he.message}, "error")
    except Exception as e:  # pragma: no cover
        yield sse_event({"error": str(e)}, "error")
