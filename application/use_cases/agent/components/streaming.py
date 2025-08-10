from __future__ import annotations

import datetime as _dt
from typing import Any, AsyncGenerator, Dict, List

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from application.prompts.agent_persona_propmt import DEFAULT_AGENT_PERSONA
from application.use_cases.agent.components.prompt_builder import \
    build_llm_parts
from application.use_cases.agent.send_agent_message_use_case import \
    SendAgentMessageUseCase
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
    import json as _json

    payload = {"event": event, **data}
    return f"event: {event}\ndata: {_json.dumps(payload, ensure_ascii=False)}\n\n"


async def _prepare_session_and_user_message(
    payload: SendMessageRequestDTO,
    user_id: str,
    use_case: SendAgentMessageUseCase,
    repo: IAgentRepository,
):
    sid = payload.session_id or _dt.datetime.now(_dt.timezone.utc).strftime(
        "%Y%m%d%H%M%S"
    )
    session = await repo.get_or_create_session(user_id=user_id, session_id=sid)
    file_ids = payload.file_ids or []
    txt_blocks: List[str] = []
    img_parts: List[Dict[str, Any]] = []
    if file_ids:
        # Reutilizamos lógica de attachments del use case principal
        txt_blocks, img_parts = await use_case._gather_attachments(user_id, file_ids)  # type: ignore[attr-defined]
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


async def agent_stream_generator(
    payload: SendMessageRequestDTO,
    user_id: str,
    use_case: SendAgentMessageUseCase,
    repo: IAgentRepository,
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
        persona = DEFAULT_AGENT_PERSONA
        summary_text = getattr(session, "summary", None) or ""
        enrichment_blocks = await use_case._maybe_enrich_company(payload.content)  # type: ignore[attr-defined]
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
            llm = ChatOpenAI(model=use_case.openai_model, temperature=settings.agent_settings.temperature)  # type: ignore[attr-defined]
        except Exception as e:  # pragma: no cover
            yield sse_event({"error": f"Modelo no disponible: {e}"}, "error")
            return
        collected = ""
        try:
            system_blocks = []
            for p in parts[:-1]:
                if p.get("type") == "text":
                    system_blocks.append(p.get("text", ""))
            system_prompt = "\n\n".join(system_blocks)
            from typing import Any as _Any

            stream_messages: list[_Any] = [SystemMessage(content=system_prompt)]
            for m in history:
                if m.role == ConversationRole.USER:
                    stream_messages.append(HumanMessage(content=m.content))
                else:
                    stream_messages.append(AIMessage(content=m.content))
            stream_messages.append(HumanMessage(content=parts[-1]["text"]))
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
