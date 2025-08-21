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
from application.use_cases.agent.components.tool_preparation import prepare_tools
from application.use_cases.agent.components.tool_execution import (
    invoke_tools_loop,
    invoke_tools_streaming,
)
from application.use_cases.agent.send_agent_message_use_case import (
    SendAgentMessageUseCase,
)
from .markdown_postprocessor import prettify_markdown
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

    # Añadir historial EXCLUYENDO el último mensaje (que es el actual del usuario)
    # ya que lo añadiremos separadamente con el formato correcto
    for m in history[:-1]:  # Excluir el último mensaje para evitar duplicados
        if m.role == ConversationRole.USER:
            stream_messages.append(HumanMessage(content=m.content))
        else:
            stream_messages.append(AIMessage(content=m.content))

    # Añadir el mensaje actual del usuario con formato correcto
    if (
        user_content_list
        and len(user_content_list) == 1
        and isinstance(user_content_list[0], dict)
        and user_content_list[0].get("type") == "text"
    ):
        # Si solo hay texto, usar string simple
        stream_messages.append(HumanMessage(content=user_content_list[0]["text"]))
    else:
        # Si hay imágenes u otros elementos, usar lista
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

        # También intentar scraping social directo
        try:
            # Usar el social_handler del use case si existe
            if hasattr(use_case, "social_handler") and use_case.social_handler:
                social_context = (
                    await use_case.social_handler.maybe_scrape_social_from_text(
                        payload.content
                    )
                )
                if social_context:
                    print(
                        f"[agent_stream_generator] Agregando contexto social: {len(social_context)} items"
                    )
                    enrichment_blocks.extend(social_context)
        except Exception as e:
            print(f"[agent_stream_generator] Error en scraping social: {e}")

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

            print(f"[agent_stream_generator] 🤖 LLM creado: model={use_case.openai_model}, temp={settings.agent_settings.temperature}")  # type: ignore[attr-defined]

            # Preparar herramientas (incluyendo scrape_social)
            print("[agent_stream_generator] Preparando herramientas para streaming...")
            llm, tool_map = prepare_tools(
                logger=getattr(use_case, "logger", None),  # Obtener logger del use case
                llm=llm,
                company_profile_uc=getattr(use_case, "_company_profile_uc", None),
                update_company_uc=getattr(use_case, "_update_company_uc", None),
                risk_scoring_service=getattr(use_case, "_risk_scoring_service", None),
                scrape_all_uc=getattr(use_case, "_scrape_all_uc", None),
            )
            print(
                f"[agent_stream_generator] Herramientas registradas: {list(tool_map.keys())}"
            )

        except Exception as e:  # pragma: no cover
            print(f"❌ [agent_stream_generator] Error creando LLM: {e}")
            yield sse_event({"error": f"Modelo no disponible: {e}"}, "error")
            return
        collected = ""
        try:
            stream_messages = _parts_to_stream_messages(parts=parts, history=history)
            print(
                f"[agent_stream_generator] 🚀 Iniciando stream con {len(stream_messages)} mensajes"
            )

            # Debug: mostrar los primeros mensajes
            for i, msg in enumerate(stream_messages[:3]):
                msg_type = type(msg).__name__
                content_preview = (
                    str(msg.content)[:200] + "..."
                    if len(str(msg.content)) > 200
                    else str(msg.content)
                )
                print(f"  📝 Mensaje {i}: {msg_type} - {content_preview}")

            chunk_count = 0
            tool_calls_detected = False
            handled_tools_via_streaming = False
            for chunk in llm.stream(stream_messages):  # type: ignore[arg-type]
                chunk_count += 1
                print(
                    f"🔄 [agent_stream_generator] Chunk {chunk_count}: {type(chunk).__name__}"
                )
                # Si el modelo intenta llamar herramientas en streaming, pivotear a modo no-stream con loop de tools
                if hasattr(chunk, "tool_calls") and chunk.tool_calls:
                    print(
                        f"🔧 [agent_stream_generator] Tool calls detected in stream: {[tc.get('name', 'unknown') for tc in chunk.tool_calls]}"
                    )
                    tool_calls_detected = True
                    # Avisar por SSE que se detectaron tools
                    try:
                        yield sse_event(
                            {
                                "tools": [
                                    tc.get("name", "unknown") for tc in chunk.tool_calls
                                ]
                            },
                            "tool_calls_detected",
                        )
                    except Exception:
                        pass
                    # Ejecutar herramientas en modo streaming, reanudando luego el stream del modelo
                    async for ev in invoke_tools_streaming(
                        getattr(use_case, "logger", None),
                        llm,
                        stream_messages,
                        tool_map,
                        initial_tool_calls=getattr(chunk, "tool_calls", None),
                    ):
                        et = ev.get("type")
                        if et == "tool_call_start":
                            yield sse_event(
                                {"tool": ev.get("tool"), "args": ev.get("args")},
                                "tool_call_start",
                            )
                        elif et == "tool_result":
                            yield sse_event(
                                {"tool": ev.get("tool"), "result": ev.get("result")},
                                "tool_result",
                            )
                        elif et == "tool_error":
                            yield sse_event(
                                {"tool": ev.get("tool"), "error": ev.get("error")},
                                "tool_error",
                            )
                        elif et == "progress":
                            # Mapea mensajes informativos a logs de tool
                            yield sse_event(
                                {"message": ev.get("message")},
                                "tool_log",
                            )
                        elif et == "llm_delta":
                            delta = ev.get("delta") or ""
                            if delta:
                                collected += delta
                                yield sse_event({"delta": delta}, "responding")
                    # Hemos manejado herramientas y sub-stream; salir del bucle principal
                    handled_tools_via_streaming = True
                    break
                # Debug del contenido del chunk
                if hasattr(chunk, "content"):
                    print(
                        f"  📄 Content: '{chunk.content}' (len={len(chunk.content) if chunk.content else 0})"
                    )
                delta = getattr(chunk, "content", None)
                if not delta:
                    print(f"  ⚠️  No delta content in chunk {chunk_count}")
                    continue
                collected += delta
                yield sse_event({"delta": delta}, "responding")

            # Decidir estrategia basada en lo que pasó durante el streaming
            if tool_calls_detected and not handled_tools_via_streaming:
                # Caso 1: El modelo quiere usar herramientas
                print(
                    "[agent_stream_generator] Switching to tool-exec mode (tool calls detected)"
                )
                final_text, tool_results = await invoke_tools_loop(
                    getattr(use_case, "logger", None), llm, stream_messages, tool_map
                )
                if not final_text and tool_results:
                    final_text = "Resultados herramientas:\n" + "\n".join(tool_results)
                final_text = final_text or "(sin respuesta)"
                try:
                    collected = prettify_markdown(final_text)
                except Exception:
                    collected = final_text
                yield sse_event({"delta": final_text}, "responding")

            elif not collected:
                # Caso 2: No se recopiló contenido durante streaming - ejecutar herramientas si están disponibles
                print(
                    f"[agent_stream_generator] No content collected from {chunk_count} chunks, trying tool execution"
                )

                # Intentar ejecutar herramientas para obtener información
                if tool_map:
                    print(
                        "[agent_stream_generator] Attempting tool execution due to no streaming content"
                    )
                    final_text, tool_results = await invoke_tools_loop(
                        getattr(use_case, "logger", None),
                        llm,
                        stream_messages,
                        tool_map,
                    )

                    if final_text:
                        collected = final_text
                    elif tool_results:
                        collected = (
                            "Basándome en la información obtenida:\n"
                            + "\n".join(tool_results)
                        )
                    else:
                        collected = "No pude obtener información específica. ¿Puedes proporcionar más detalles?"

                    try:
                        collected = prettify_markdown(collected)
                    except Exception:
                        pass  # Use raw text if markdown fails

                    yield sse_event({"delta": collected}, "responding")
                    print(
                        f"[agent_stream_generator] ✅ Tool execution result: {len(collected)} characters"
                    )
                else:
                    # Sin herramientas disponibles, usar respuesta simple
                    user_message = payload.content.strip().lower()
                    is_simple_greeting = user_message in [
                        "hola",
                        "hello",
                        "hi",
                        "hey",
                        "buenas",
                        "saludos",
                    ]

                    if is_simple_greeting:
                        collected = "¡Hola! 👋 Soy tu asistente de análisis financiero. ¿En qué puedo ayudarte hoy?"
                    else:
                        collected = "Entiendo tu consulta. ¿Podrías ser más específico sobre qué tipo de análisis o información necesitas?"

                    yield sse_event({"delta": collected}, "responding")
            else:
                # Caso 3: Se recopiló contenido correctamente durante streaming
                print(
                    f"[agent_stream_generator] ✅ Streaming successful: {len(collected)} characters collected"
                )

            print(
                f"[agent_stream_generator] ✅ Stream completado. Chunks procesados: {chunk_count}, Respuesta final: {len(collected)} caracteres"
            )

        except Exception as e:  # pragma: no cover
            print(f"❌ [agent_stream_generator] Error en stream: {e}")
            import traceback

            print(traceback.format_exc())
            yield sse_event({"error": f"Fallo modelo: {e}"}, "error")
            collected = ""
        agent_msg = AgentMessageEntity(
            message_id=None,
            session_id=session.session_id,
            user_id=user_id,
            role=ConversationRole.AGENT,
            content=(collected or "(respuesta vacía)"),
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
