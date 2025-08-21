from __future__ import annotations

import datetime as _dt
from typing import Any, AsyncGenerator, Dict, List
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
    invoke_tools_loop_with_streaming,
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

from infrastructure.logging import get_logger

logger = get_logger("agent_streaming")


def sse_event(data: Dict[str, Any], event: str) -> str:
    """Formatea un evento SSE similar al usado previamente en rutas.

    Mantiene compatibilidad: 'event: <tipo>' seguido de JSON en 'data:'.
    """
    payload = {"event": event, **data}
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


def _enhance_tool_results_md(raw: str) -> str:
    """Intenta transformar la salida cruda de tool_results en Markdown estructurado.

    Busca patrones como:
      get_company_profile_by_ruc: {...dict...}
      scrape_social: Social media information found for <url>:
      Información extraída de Linkedin (@handle): (bullets)

    Si falla cualquier parsing, devuelve el texto original.
    """
    import ast

    try:
        if "get_company_profile_by_ruc:" not in raw and "scrape_social:" not in raw:
            return raw
        lines = [l for l in raw.splitlines()]
        companies: List[Dict[str, Any]] = []
        social_blocks: List[Dict[str, Any]] = []
        i = 0
        current_social: Dict[str, Any] | None = None
        while i < len(lines):
            line = lines[i].strip()
            if line.startswith("get_company_profile_by_ruc:"):
                _, data_part = line.split(":", 1)
                data_part = data_part.strip()
                # a veces hay dicts con comillas simples -> literal_eval
                try:
                    comp = ast.literal_eval(data_part)
                    if isinstance(comp, dict):
                        companies.append(comp)
                except Exception:
                    pass
            elif line.startswith("scrape_social: Social media information found for"):
                # cerrar bloque anterior
                if current_social:
                    social_blocks.append(current_social)
                # iniciar nuevo bloque
                url = line.split(" for ", 1)[-1].rstrip(":")
                current_social = {"url": url, "platform": None, "bullets": []}
            elif line.startswith("Información extraída de "):
                # Ej: Información extraída de Linkedin (@elrosado):
                try:
                    after = line.removeprefix("Información extraída de ")
                    plat_part, _ = after.split(":", 1)
                    platform = plat_part.split(" ")[0]
                    if current_social is not None:
                        current_social["platform"] = platform.lower()
                except Exception:
                    pass
            elif line.startswith("• ") or line.startswith("- "):
                bullet = line.lstrip("•- ").strip()
                if current_social is not None and bullet:
                    current_social["bullets"].append(bullet)
            i += 1
        if current_social:
            social_blocks.append(current_social)

        if not companies and not social_blocks:
            return raw

        out: List[str] = ["## Análisis Estructurado"]
        if companies:
            out.append("### Perfiles de Compañía")
            for comp in companies:
                tax_id = comp.get("tax_id") or comp.get("taxId") or "(sin RUC)"
                name = (
                    comp.get("business_name")
                    or comp.get("businessName")
                    or "(sin nombre)"
                )
                out.append(f"#### {name} (RUC {tax_id})")
                # Campos principales
                fields = [
                    ("Razón Social", name),
                    ("Estado Legal", comp.get("legal_status")),
                    ("Tipo", comp.get("company_type")),
                    ("Fecha Constitución", comp.get("incorporation_date")),
                    ("Dirección", comp.get("address")),
                    ("CIIU", comp.get("ciiu")),
                    ("Riesgo (score)", comp.get("risk_score")),
                    ("Nivel de Riesgo", comp.get("risk_level")),
                    ("Confianza (score)", comp.get("confidence_score")),
                    ("Nivel de Confianza", comp.get("confidence_level")),
                ]
                out.append("| Campo | Valor |")
                out.append("|:------|:------|")
                for k, v in fields:
                    if v in (None, "", []):
                        v = "—"
                    out.append(f"| {k} | {v} |")
                rep = comp.get("representative") or comp.get("representatives")
                if rep:
                    out.append("")
                    out.append("**Representación Legal:**")
                    out.append("")
                    out.append(f"```,\n{rep}\n```")
                out.append("")
        if social_blocks:
            out.append("### Huella en Redes Sociales")
            for sb in social_blocks:
                platform = sb.get("platform") or "Red Social"
                url = sb.get("url") or ""
                out.append(f"#### {platform.title()} ({url})")
                for b in sb.get("bullets", []):
                    # Normalizar bullets tipo "Nombre: Valor"
                    if b.startswith("Nombre: "):
                        out.append(f"- {b}")
                    else:
                        out.append(f"- {b}")
                out.append("")
        return "\n".join(out).strip()
    except Exception:
        return raw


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
            logger.warning(
                "[_prepare_session_and_user_message] Falló gather_attachments; se continúa sin adjuntos",
                exc_info=True,
            )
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
    for m in history[:-1]:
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
            logger.warning(
                "[agent_stream_generator] resolve_persona_and_summary falló; se usan valores por defecto",
                exc_info=True,
            )
            persona, summary_text = ("", getattr(session, "summary", None) or "")
        enrichment_blocks: List[str] = []
        try:
            enrichment_blocks = await use_case._maybe_enrich_company(payload.content)  # type: ignore[attr-defined]
        except Exception:
            logger.debug(
                "[agent_stream_generator] _maybe_enrich_company devolvió error; se continúa sin ese enriquecimiento",
                exc_info=True,
            )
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
                    logger.info(
                        "[agent_stream_generator] Agregando contexto social: %s items",
                        len(social_context),
                    )
                    enrichment_blocks.extend(social_context)
        except Exception as e:
            logger.error(
                "[agent_stream_generator] Error en scraping social: %s",
                e,
                exc_info=True,
            )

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

            logger.info(
                "[agent_stream_generator] 🤖 LLM creado: model=%s, temp=%s",
                use_case.openai_model,
                settings.agent_settings.temperature,
            )

            logger.debug(
                "[agent_stream_generator] Preparando herramientas para streaming..."
            )
            llm, tool_map = prepare_tools(
                logger=getattr(
                    use_case, "logger", logger
                ),  # usar logger del use case si existe
                llm=llm,
                company_profile_uc=getattr(use_case, "_company_profile_uc", None),
                update_company_uc=getattr(use_case, "_update_company_uc", None),
                risk_scoring_service=getattr(use_case, "_risk_scoring_service", None),
                scrape_all_uc=getattr(use_case, "_scrape_all_uc", None),
            )
            logger.info(
                "[agent_stream_generator] Herramientas registradas: %s",
                list(tool_map.keys()),
            )

        except Exception as e:  # pragma: no cover
            logger.error(
                "[agent_stream_generator] ❌ Error creando LLM o preparando herramientas"
            )
            yield sse_event({"error": f"Modelo no disponible: {e}"}, "error")
            return

        collected = ""
        try:
            stream_messages = _parts_to_stream_messages(parts=parts, history=history)
            logger.info(
                "[agent_stream_generator] 🚀 Iniciando stream con %s mensajes",
                len(stream_messages),
            )

            # Debug: mostrar los primeros mensajes
            for i, msg in enumerate(stream_messages[:3]):
                msg_type = type(msg).__name__
                content_preview_full = str(msg.content)
                content_preview = (
                    content_preview_full[:200] + "..."
                    if len(content_preview_full) > 200
                    else content_preview_full
                )
                logger.debug("  📝 Mensaje %s: %s - %s", i, msg_type, content_preview)

            chunk_count = 0
            tool_calls_detected = False
            handled_tools_via_streaming = False
            for chunk in llm.stream(stream_messages):  # type: ignore[arg-type]
                chunk_count += 1
                logger.debug(
                    "🔄 [agent_stream_generator] Chunk %s: %s",
                    chunk_count,
                    type(chunk).__name__,
                )
                # Si el modelo intenta llamar herramientas en streaming, pivotear a modo no-stream con loop de tools
                if hasattr(chunk, "tool_calls") and chunk.tool_calls:
                    tool_names = [tc.get("name", "unknown") for tc in chunk.tool_calls]
                    logger.info(
                        "🔧 [agent_stream_generator] Tool calls detectados en stream: %s",
                        tool_names,
                    )
                    tool_calls_detected = True
                    # Avisar por SSE que se detectaron tools
                    try:
                        yield sse_event(
                            {"tools": tool_names},
                            "tool_calls_detected",
                        )
                    except Exception:
                        logger.debug(
                            "Fallo al emitir SSE tool_calls_detected", exc_info=True
                        )
                    # Ejecutar herramientas en modo streaming, reanudando luego el stream del modelo
                    async for ev in invoke_tools_streaming(
                        getattr(use_case, "logger", logger),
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
                    logger.debug(
                        "  📄 Content len=%s",
                        len(chunk.content) if chunk.content else 0,
                    )
                delta = getattr(chunk, "content", None)
                if not delta:
                    logger.debug("  ⚠️  Sin delta content en chunk %s", chunk_count)
                    continue
                collected += delta
                yield sse_event({"delta": delta}, "responding")

            # Decidir estrategia basada en lo que pasó durante el streaming
            if tool_calls_detected and not handled_tools_via_streaming:
                # Caso 1: El modelo quiere usar herramientas
                logger.info(
                    "[agent_stream_generator] Switching to tool-exec mode (tool calls detected)"
                )
                final_text, tool_results = await invoke_tools_loop(
                    getattr(use_case, "logger", logger), llm, stream_messages, tool_map
                )
                if not final_text and tool_results:
                    final_text = "Resultados herramientas:\n" + "\n".join(tool_results)
                final_text = final_text or "(sin respuesta)"
                try:
                    collected = prettify_markdown(_enhance_tool_results_md(final_text))
                except Exception:
                    collected = final_text
                yield sse_event({"delta": final_text}, "responding")

            elif not collected:
                # Caso 2: No se recopiló contenido durante streaming - ejecutar herramientas si están disponibles
                logger.warning(
                    "[agent_stream_generator] No content collected from %s chunks, intentando ejecución de herramientas",
                    chunk_count,
                )

                # Intentar ejecutar herramientas para obtener información
                if tool_map:
                    logger.info(
                        "[agent_stream_generator] Attempting tool execution due to no streaming content"
                    )
                    # Nueva estrategia: ejecutar loop de herramientas con eventos de progreso controlados
                    yield sse_event(
                        {"message": "🔧 Ejecutando herramientas..."}, "tool_mode"
                    )
                    final_text = None
                    tool_results: List[str] = []
                    async for ev in invoke_tools_loop_with_streaming(
                        getattr(use_case, "logger", logger),
                        llm,
                        stream_messages,
                        tool_map,
                    ):
                        et = ev.get("type")
                        if et == "progress":
                            yield sse_event({"message": ev.get("message")}, "tool_log")
                        elif et == "result":
                            final_text = ev.get("final_text")
                            tool_results = ev.get("tool_results") or []
                    # Construir respuesta final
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
                        collected = prettify_markdown(
                            _enhance_tool_results_md(collected)
                        )
                    except Exception:
                        pass
                    yield sse_event({"delta": collected}, "responding")
                    logger.info(
                        "[agent_stream_generator] ✅ Tool execution result: %s characters",
                        len(collected),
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
                        collected   = "¡Hola! 👋 Soy tu asistente de análisis financiero. ¿En qué puedo ayudarte hoy?"
                    else:
                        collected = "Entiendo tu consulta. ¿Podrías ser más específico sobre qué tipo de análisis o información necesitas?"

                    yield sse_event({"delta": collected}, "responding")
            else:
                # Caso 3: Se recopiló contenido correctamente durante streaming
                logger.info(
                    "[agent_stream_generator] ✅ Streaming successful: %s characters collected",
                    len(collected),
                )

            logger.info(
                "[agent_stream_generator] ✅ Stream completado. Chunks procesados: %s, Respuesta final: %s chars",
                chunk_count,
                len(collected),
            )

        except Exception as e:  # pragma: no cover
            logger.error(f"❌ [agent_stream_generator] Error en stream: {e}")
            yield sse_event({"error": f"Fallo modelo: {e}"}, "error")
            collected = ""
        agent_msg = AgentMessageEntity(
            message_id=None,
            session_id=session.session_id,
            user_id=user_id,
            role=ConversationRole.AGENT,
            content=prettify_markdown(collected or "(respuesta vacía)"),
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
        logger.warning("[agent_stream_generator] ResourceNotFoundError: %s", he.message)
        yield sse_event({"error": he.message}, "error")
    except Exception as e:  # pragma: no cover
        logger.error("[agent_stream_generator] Error inesperado")
        yield sse_event({"error": str(e)}, "error")
