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
    execute_tool_calls,
)
from application.use_cases.agent.send_agent_message_use_case import (
    SendAgentMessageUseCase,
)
from infrastructure.logging.decorators import log_execution, log_performance
from .markdown_postprocessor import prettify_markdown
from domain.entities.agent.agent_message import AgentMessageEntity
from domain.enums.conversation_roles import ConversationRole
from domain.exceptions import ResourceNotFoundError
from domain.repositories.agent_repository import IAgentRepository
from dtos.request.agent.send_message_request import SendMessageRequestDTO
from infrastructure.core.settings_config import settings

from infrastructure.logging import get_logger

logger = get_logger("agent_streaming")
_EMPTY_FALLBACK = "(sin respuesta)"


async def _ainvoke_compat(model, messages):
    """Compatibilidad para invocar un IChatLLM de forma asíncrona.

    Usa invoke en un hilo si no existe ainvoke.
    """
    import asyncio as _asyncio

    if hasattr(model, "ainvoke"):
        return await model.ainvoke(messages)  # type: ignore[attr-defined]
    return await _asyncio.to_thread(model.invoke, messages)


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
                    out.append("**Representación Legal**")
                    out.append("")
                    # Normalizar a estructura
                    rep_rows: List[Dict[str, Any]] = []
                    try:
                        import ast as _ast

                        if isinstance(rep, str):
                            # Intentar convertir string de dict/lista a objeto
                            if ("{" in rep) or ("[" in rep):
                                rep_val = _ast.literal_eval(rep)
                            else:
                                rep_val = rep
                        else:
                            rep_val = rep
                    except Exception:
                        rep_val = rep

                    if isinstance(rep_val, dict):
                        rep_rows = [rep_val]
                    elif isinstance(rep_val, list):
                        rep_rows = [r for r in rep_val if isinstance(r, dict)]

                    if rep_rows:
                        out.append("| Identificación | Nombre |")
                        out.append("|:---------------|:-------|")
                        for r in rep_rows:
                            ident = r.get("identificacion") or r.get("id") or "—"
                            nombre = r.get("nombre") or r.get("name") or "—"
                            out.append(f"| {ident} | {nombre} |")
                    else:
                        # Fallback simple legible sin bloque de código
                        out.append(f"- {str(rep_val)}")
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


@log_execution(include_args=False, include_result=True, log_level="INFO")
@log_performance(threshold_seconds=7.0)
async def agent_stream_generator(
    payload: SendMessageRequestDTO,
    user_id: str,
    use_case: SendAgentMessageUseCase,
    repo: IAgentRepository,
    llm_factory: IChatLLMFactory,
) -> AsyncGenerator[str, None]:
    logger.info("[agent_stream_generator] Iniciando stream para user_id=%s", user_id)
    yield sse_event({"status": "starting"}, "start")
    try:
        # Guardar mensaje de usuario y contexto
        logger.debug("[agent_stream_generator] Guardando mensaje de usuario")
        session, user_msg, txt_blocks, img_parts = (
            await _prepare_session_and_user_message(payload, user_id, use_case, repo)
        )
        logger.info(
            "[agent_stream_generator] Sesión %s creada/recuperada", session.session_id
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

        logger.debug("[agent_stream_generator] Recuperando historial de mensajes")
        history = await repo.list_messages(
            user_id=user_id,
            session_id=session.session_id,
            limit=settings.agent_settings.history_limit,
        )
        logger.info(
            "[agent_stream_generator] Historial cargado, total=%s", len(history)
        )

        # Persona/summary
        try:
            persona, summary_text = resolve_persona_and_summary(session)
            logger.debug(
                "[agent_stream_generator] resumen_len=%s", len(summary_text or "")
            )
        except Exception as ex:
            logger.warning(
                "[agent_stream_generator] Error resolviendo persona/summary: %s", ex
            )
            persona, summary_text = ("", getattr(session, "summary", None) or "")

        enrichment_blocks: List[str] = []
        try:
            enrichment_blocks = await use_case._maybe_enrich_company(payload.content)  # type: ignore
            logger.debug(
                "[agent_stream_generator] enrichment_blocks=%s", len(enrichment_blocks)
            )
        except Exception as ex:
            logger.warning("[agent_stream_generator] Error en enrich_company: %s", ex)
            enrichment_blocks = []

        # Scraping social directo
        if hasattr(use_case, "social_handler") and use_case.social_handler:
            try:
                logger.debug(
                    "[agent_stream_generator] Ejecutando scraping social desde texto"
                )
                social_context = (
                    await use_case.social_handler.maybe_scrape_social_from_text(
                        payload.content
                    )
                )
                if social_context:
                    enrichment_blocks.extend(social_context)
                    logger.info(
                        "[agent_stream_generator] Scrap social agregado, bloques=%s",
                        len(social_context),
                    )
            except Exception as e:
                logger.error("[agent_stream_generator] Error en scraping social: %s", e)

        # Construir partes de entrada
        logger.debug("[agent_stream_generator] Construyendo partes de entrada")
        parts = build_llm_parts(
            persona=persona,
            summary_text=summary_text,
            history=history,
            agent_cfg=settings.agent_settings,
            attachments_text_blocks=enrichment_blocks + txt_blocks,
            attachments_image_parts=img_parts,
            user_content=payload.content,
        )

        # Crear modelo + herramientas
        logger.debug("[agent_stream_generator] Creando LLM y preparando herramientas")
        llm = llm_factory.create(
            model=use_case.openai_model,  # type: ignore
            temperature=settings.agent_settings.temperature,
        )
        llm, tool_map = prepare_tools(
            logger=getattr(use_case, "logger", logger),
            llm=llm,
            company_profile_uc=getattr(use_case, "_company_profile_uc", None),
            update_company_uc=getattr(use_case, "_update_company_uc", None),
            risk_scoring_service=getattr(use_case, "_risk_scoring_service", None),
            scrape_all_uc=getattr(use_case, "_scrape_all_uc", None),
            scrape_single_factory=getattr(use_case, "_scrape_single_factory", None),
            user_text=payload.content,
        )
        logger.info(
            "[agent_stream_generator] Herramientas registradas=%s", len(tool_map)
        )

        collected = ""
        stream_messages = _parts_to_stream_messages(parts=parts, history=history)
        logger.debug(
            "[agent_stream_generator] Iniciando stream con %s mensajes",
            len(stream_messages),
        )

        # Ejecutar en streaming
        tool_calls_detected = False
        for chunk in llm.stream(stream_messages):
            print()
            print(f"[agent_stream_generator] chunk={chunk}")
            print()
            if hasattr(chunk, "tool_calls") and chunk.tool_calls:
                logger.info(
                    "[agent_stream_generator] Tool calls detectadas: %s",
                    chunk.tool_calls,
                )
                tool_calls_detected = True
                tool_names = [tc.get("name", "unknown") for tc in chunk.tool_calls]
                yield sse_event({"tools": tool_names}, "tool_calls_detected")

                # Ejecutar tools en una sola pasada
                final_text, tool_results = await invoke_tools_loop(
                    getattr(use_case, "logger", logger), llm, stream_messages, tool_map
                )
                logger.debug(
                    "[agent_stream_generator] invoke_tools_loop retornó %s resultados",
                    len(tool_results),
                )
                # Si hay resultados de tools, SIEMPRE sintetizar un análisis final
                if tool_results:
                    raw = final_text or ""
                    raw += (
                        ("\n\n" if raw else "")
                        + "Resultados herramientas:\n"
                        + "\n".join(tool_results)
                    )
                    summary_input = _enhance_tool_results_md(raw)
                    try:
                        # Inyectar contexto de enriquecimiento (perfil/scoring) para guiar el análisis completo
                        enrich_txt = "\n\n".join(
                            [b for b in (enrichment_blocks or []) if b and b.strip()]
                        )
                        context_block = (
                            (
                                "Contexto adicional (perfil/scoring):\n"
                                + enrich_txt
                                + "\n\n"
                            )
                            if enrich_txt
                            else ""
                        )
                        analysis_prompt = (
                            "Con base en los siguientes resultados de herramientas (verificados), elabora el análisis solicitado en el formato indicado (Resumen ejecutivo, Score de riesgo, Score de confianza, Justificación, Recomendaciones, Vacíos/Inconsistencias, Siguiente paso). Si faltan datos, igualmente incluye cada sección indicando 'faltante' y recomendaciones para obtenerlos. No repitas los dicts crudos ni la tabla literal: sintetiza y presenta conclusiones claras.\n\n"
                            + context_block
                            + summary_input
                        )
                        followup_messages = list(stream_messages) + [
                            HumanMessage(content=analysis_prompt)
                        ]
                        # Usar un modelo sin herramientas para la redacción
                        analysis_llm = llm_factory.create(
                            model=use_case.openai_model,  # type: ignore
                            temperature=settings.agent_settings.temperature,
                        )
                        had_delta = False
                        for ch in analysis_llm.stream(followup_messages):
                            delta2 = getattr(ch, "content", None)
                            if delta2:
                                had_delta = True
                                collected += delta2
                                yield sse_event({"delta": delta2}, "responding")
                        # Si el modelo no incluyó las secciones esperadas, anexar un resumen determinista
                        if collected and not _has_required_sections(collected):
                            appended = _build_min_analysis(
                                summary_input, enrichment_blocks
                            )
                            if appended:
                                collected += "\n\n" + appended
                                yield sse_event(
                                    {"delta": "\n\n" + appended}, "responding"
                                )
                        if not had_delta:
                            resp2 = await _ainvoke_compat(
                                analysis_llm, followup_messages
                            )
                            content2 = getattr(resp2, "content", None)
                            if content2:
                                collected = prettify_markdown(str(content2))
                                if not _has_required_sections(collected):
                                    appended = _build_min_analysis(
                                        summary_input, enrichment_blocks
                                    )
                                    if appended:
                                        collected += "\n\n" + appended
                                yield sse_event({"delta": collected}, "responding")
                            else:
                                collected = prettify_markdown(
                                    summary_input or _EMPTY_FALLBACK
                                )
                                yield sse_event({"delta": collected}, "responding")
                    except Exception:
                        logger.exception(
                            "[agent_stream_generator] Final pass failed; sending structured results"
                        )
                        collected = prettify_markdown(summary_input or _EMPTY_FALLBACK)
                        yield sse_event({"delta": collected}, "responding")
                else:
                    # Sin tools: enviar lo que haya respondido el modelo
                    collected = prettify_markdown(final_text or _EMPTY_FALLBACK)
                    yield sse_event({"delta": collected}, "responding")
                break

            delta = getattr(chunk, "content", None)
            if delta:
                collected += delta
                yield sse_event({"delta": delta}, "responding")

        if not collected and not tool_calls_detected:
            # Fallback a invocación no-stream para capturar contenido o tools
            logger.warning(
                "[agent_stream_generator] No se generó respuesta ni tool calls (stream); intentando fallback invoke"
            )
            try:
                if hasattr(llm, "ainvoke"):
                    resp = await llm.ainvoke(stream_messages)  # type: ignore[attr-defined]
                else:
                    import asyncio as _asyncio

                    resp = await _asyncio.to_thread(llm.invoke, stream_messages)

                tool_calls = getattr(resp, "tool_calls", None) or []
                if tool_calls:
                    logger.info(
                        "[agent_stream_generator] Tool calls detectadas en fallback: %s",
                        tool_calls,
                    )
                    yield sse_event(
                        {"tools": [tc.get("name", "unknown") for tc in tool_calls]},
                        "tool_calls_detected",
                    )
                    # Ejecutar las tool calls detectadas directamente, sin otra invocación al LLM
                    tool_results = await execute_tool_calls(
                        getattr(use_case, "logger", logger), tool_calls, tool_map
                    )
                    final_text = "Resultados herramientas:\n" + "\n".join(tool_results)
                    final_text = _enhance_tool_results_md(final_text)
                    # Segunda pasada para redacción del análisis completo
                    try:
                        # Incluir enriquecimiento (perfil/scoring) para asegurar secciones completas
                        enrich_txt2 = "\n\n".join(
                            [b for b in (enrichment_blocks or []) if b and b.strip()]
                        )
                        context_block2 = (
                            (
                                "Contexto adicional (perfil/scoring):\n"
                                + enrich_txt2
                                + "\n\n"
                            )
                            if enrich_txt2
                            else ""
                        )
                        analysis_prompt = (
                            "Con base en los siguientes resultados de herramientas (verificados), elabora el análisis solicitado en el formato indicado (Resumen ejecutivo, Score de riesgo, Score de confianza, Justificación, Recomendaciones, Vacíos/Inconsistencias, Siguiente paso). Si faltan datos, igualmente incluye cada sección indicando 'faltante' y recomendaciones para obtenerlos. No repitas los dicts crudos ni la tabla literal: sintetiza y presenta conclusiones claras.\n\n"
                            + context_block2
                            + (final_text or "")
                        )
                        followup_messages = list(stream_messages) + [
                            HumanMessage(content=analysis_prompt)
                        ]
                        # Usar un modelo sin herramientas para la redacción
                        analysis_llm = llm_factory.create(
                            model=use_case.openai_model,  # type: ignore
                            temperature=settings.agent_settings.temperature,
                        )
                        had_delta2 = False
                        for ch2 in analysis_llm.stream(followup_messages):
                            delta3 = getattr(ch2, "content", None)
                            if delta3:
                                had_delta2 = True
                                collected += delta3
                                yield sse_event({"delta": delta3}, "responding")
                        if collected and not _has_required_sections(collected):
                            appended2 = _build_min_analysis(
                                final_text, enrichment_blocks
                            )
                            if appended2:
                                collected += "\n\n" + appended2
                                yield sse_event(
                                    {"delta": "\n\n" + appended2}, "responding"
                                )
                        if not had_delta2:
                            resp3 = await _ainvoke_compat(
                                analysis_llm, followup_messages
                            )
                            content3 = getattr(resp3, "content", None)
                            if content3:
                                collected = prettify_markdown(str(content3))
                                if not _has_required_sections(collected):
                                    appended2b = _build_min_analysis(
                                        final_text, enrichment_blocks
                                    )
                                    if appended2b:
                                        collected += "\n\n" + appended2b
                                yield sse_event({"delta": collected}, "responding")
                            else:
                                collected = prettify_markdown(
                                    final_text or _EMPTY_FALLBACK
                                )
                                yield sse_event({"delta": collected}, "responding")
                    except Exception:
                        logger.exception(
                            "[agent_stream_generator] Final pass (fallback) failed; sending structured results"
                        )
                        collected = prettify_markdown(final_text or _EMPTY_FALLBACK)
                        yield sse_event({"delta": collected}, "responding")
                else:
                    content = getattr(resp, "content", None)
                    if content:
                        collected = prettify_markdown(str(content))
                        yield sse_event({"delta": collected}, "responding")
                    else:
                        # Intentar sintetizar algo útil desde el contexto disponible
                        logger.debug(
                            "[agent_stream_generator] Fallback sin contenido; sintetizando desde contexto",
                        )
                        collected = _synthesize_from_context(
                            enrichment_blocks=enrichment_blocks,
                            summary_text=summary_text,
                        )
                        yield sse_event({"delta": collected}, "responding")
            except Exception:
                logger.exception("[agent_stream_generator] Fallback invoke failed")
                collected = _synthesize_from_context(
                    enrichment_blocks=enrichment_blocks,
                    summary_text=summary_text,
                )
                # Emitir también en caso de error de fallback
                yield sse_event({"delta": collected}, "responding")

        # Guardar mensaje del agente
        logger.debug("[agent_stream_generator] Guardando mensaje final del agente")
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
        logger.info(
            "[agent_stream_generator] Respuesta guardada con id=%s",
            agent_msg.message_id,
        )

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
        logger.error("[agent_stream_generator] ResourceNotFoundError: %s", he.message)
        yield sse_event({"error": he.message}, "error")
    except Exception as e:
        logger.exception("[agent_stream_generator] Error inesperado")
        yield sse_event({"error": str(e)}, "error")


# --- Helpers de respaldo -----------------------------------------------------
def _synthesize_from_context(
    *, enrichment_blocks: list[str], summary_text: str | None
) -> str:
    """Cuando el LLM no devuelve contenido, construir una respuesta mínima útil.

    Usa bloques de enriquecimiento (empresa/riesgo) y el summary si existe.
    Mantiene un formato amigable para el cliente.
    """
    parts: list[str] = []
    if summary_text:
        parts.append("Resumen previo\n- " + summary_text.strip())
    if enrichment_blocks:
        # Tomar hasta 2 bloques para no saturar
        eb = [b.strip() for b in enrichment_blocks if b and b.strip()][:2]
        if eb:
            parts.append("Datos relevantes\n" + "\n\n".join(eb))
    if not parts:
        parts.append(
            "No pude generar respuesta automática con el modelo. ¿Puedes darme más detalles o reformular tu solicitud?"
        )
    else:
        parts.append(
            "Próximos pasos\n- Puedo intentar nuevamente con más contexto (p. ej., RUC, período, objetivo).\n- También puedo ejecutar herramientas de perfil/actualización si lo indicas."
        )
    return prettify_markdown("\n\n".join(parts))


# --- Deterministic post-processing to ensure required sections ---------------
def _has_required_sections(text: str) -> bool:
    try:
        t = (text or "").lower()
        required = [
            "resumen ejecutivo",
            "score de riesgo",
            "score de confianza",
            "justificación",
            "recomendaciones",
        ]
        return all(s in t for s in required)
    except Exception:
        return False


def _extract_company_fields_from_md(md: str) -> dict:
    import re

    info: dict[str, Any] = {}
    if not md:
        return info
    lines = md.splitlines()
    i = 0
    in_company = False
    in_table = False
    while i < len(lines):
        line = lines[i]
        if line.startswith("### Perfiles de Compañía"):
            in_company = True
        elif in_company and line.startswith("#### "):
            # #### NAME (RUC 123)
            m = re.match(r"^####\s+(.+?)\s*\(RUC\s+([^)]+)\)\s*$", line)
            if m:
                info["business_name"] = m.group(1).strip()
                info["tax_id"] = m.group(2).strip()
        elif in_company and line.startswith("| "):
            in_table = True
            parts = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(parts) >= 2:
                key = parts[0].lower()
                val = parts[1]
                if not (key.startswith(":") or key.startswith("-")):
                    if key.startswith("razón social"):
                        info["business_name"] = val
                    elif key.startswith("estado legal") or key == "estado":
                        info["legal_status"] = val
                    elif key.startswith("fecha constitución"):
                        info["incorporation_date"] = val
                    elif key.startswith("riesgo (score)"):
                        info["risk_score"] = val
                    elif key.startswith("nivel de riesgo"):
                        info["risk_level"] = val
                    elif key.startswith("confianza (score)"):
                        info["confidence_score"] = val
                    elif key.startswith("nivel de confianza"):
                        info["confidence_level"] = val
        elif in_company and in_table and line.strip() == "":
            break
        i += 1
    return info


def _parse_scores_from_text(text: str) -> tuple[float | None, float | None]:
    import re

    if not text:
        return None, None
    # Try to capture decimals like 0.49 or percentages 49%
    risk = None
    conf = None
    try:
        m1 = re.search(r"score\s*de\s*riesgo\D*(\d+(?:\.\d+)?)", text, re.IGNORECASE)
        if m1:
            v = float(m1.group(1))
            risk = v if v <= 1.5 else v / 100.0
        m2 = re.search(r"score\s*de\s*confianza\D*(\d+(?:\.\d+)?)", text, re.IGNORECASE)
        if m2:
            v = float(m2.group(1))
            conf = v if v <= 1.5 else v / 100.0
    except Exception:
        pass
    return risk, conf


def _build_min_analysis(
    structured_md: str | None, enrichment_blocks: list[str] | None
) -> str:
    """Build a minimal but complete analysis with all required sections.

    Uses the structured tool results markdown and enrichment text to synthesize
    a predictable analysis when the model output is incomplete.
    """
    try:
        structured = structured_md or ""
        enrichment_text = "\n\n".join(
            [b.strip() for b in (enrichment_blocks or []) if b and b.strip()]
        )
        company = _extract_company_fields_from_md(structured)

        def _to_float(v):
            try:
                return float(str(v).strip())
            except Exception:
                return None

        risk_level = company.get("risk_level")
        risk_score = _to_float(company.get("risk_score"))
        conf_score = _to_float(company.get("confidence_score"))
        if risk_score is None or conf_score is None:
            r2, c2 = _parse_scores_from_text(enrichment_text)
            if risk_score is None:
                risk_score = r2
            if conf_score is None:
                conf_score = c2

        name = company.get("business_name") or "(empresa)"
        ruc = company.get("tax_id") or "(RUC)"
        legal = company.get("legal_status") or "—"
        inc = company.get("incorporation_date") or "—"
        rs_pct = (
            f"{round(risk_score * 100):.0f}%"
            if isinstance(risk_score, (int, float))
            else "faltante"
        )
        cs_pct = (
            f"{round(conf_score * 100):.0f}%"
            if isinstance(conf_score, (int, float))
            else "faltante"
        )

        lines: list[str] = []
        lines.append("## Resumen ejecutivo")
        lines.append(
            f"Empresa: {name} (RUC {ruc}). Estado {legal}. Constitución: {inc}. Scoring automático inicial muestra riesgo {rs_pct} y confianza {cs_pct}. Dado que faltan variables financieras/operativas, el resultado es preliminar."
        )

        lines.append("")
        lines.append("### Perfil básico")
        lines.append("| Campo | Valor | FUENTE |")
        lines.append("|---|---:|---|")
        lines.append(f"| RUC | {ruc} | Perfil Empresa (historial reciente) |")
        lines.append(f"| Razón social | {name} | Perfil Empresa (historial reciente) |")
        lines.append(
            f"| Estado | {legal if legal else '-'} | Perfil Empresa (historial reciente) |"
        )
        lines.append("| Tipo | - | Perfil Empresa (historial reciente) |")
        lines.append("| Sector / CIIU | - | Perfil Empresa (historial reciente) |")
        lines.append(
            f"| Antigüedad (constitución) | {inc if inc else '-'} | Perfil Empresa (historial reciente) |"
        )

        lines.append("")
        lines.append("## Hallazgos")
        lines.append("")
        lines.append("### Scoring inicial")
        lines.append("| Métrica | Valor | Interpretación breve | FUENTE |")
        lines.append("|---|---:|---|---|")
        risk_pct_disp = (
            f"{round((risk_score or 0) * 100):.0f}%"
            if isinstance(risk_score, (int, float))
            else "-"
        )
        conf_pct_disp = (
            f"{round((conf_score or 0) * 100):.0f}%"
            if isinstance(conf_score, (int, float))
            else "-"
        )
        risk_label = risk_level or "(según scoring automático)"
        conf_note = (
            "Confianza baja"
            if (isinstance(conf_score, (int, float)) and conf_score < 0.6)
            else "—"
        )
        lines.append(
            f"| Score de riesgo (raw) | {risk_pct_disp} | Clasificación inicial: {risk_label} | Scoring Automático Inicial (historial reciente) |"
        )
        lines.append(
            f"| Score de confianza | {conf_pct_disp} | {conf_note} | Scoring Automático Inicial (historial reciente) |"
        )

        lines.append("")
        lines.append("### Justificación")
        lines.append(
            "- Datos financieros críticos ausentes: estados de resultados, balance, flujo de caja, historial de cartera y morosidad. FUENTE: Perfil Empresa — faltante."
        )
        lines.append(
            "- El scoring automático y la confianza reportada indican incertidumbre, por lo que se requiere documentación adicional. FUENTE: Scoring Automático Inicial."
        )
        lines.append(
            "- La empresa figura ACTIVA y con antigüedad registrada, pero sin sector/CIIU ni tipo documentados no se puede contextualizar el riesgo operativo. FUENTE: Perfil Empresa."
        )

        lines.append("")
        lines.append("### Vacíos / Inconsistencias")
        lines.append("| Variable crítica | Presente | Comentario |")
        lines.append("|---|---:|---|")
        lines.append("| Estados financieros (últimos 2 años) | No | faltante |")
        lines.append("| Flujo de caja y periodicidad | No | faltante |")
        lines.append("| Activos / Pasivos / Patrimonio | No | faltante |")
        lines.append("| Historial de cartera / morosidad | No | faltante |")
        lines.append("| Referencias comerciales / proveedores | No | faltante |")
        lines.append("| Sector / CIIU | No | faltante |")
        lines.append("| Tipo de empresa | No | faltante |")
        lines.append("| Datos registrales básicos | Sí | disponibles |")

        lines.append("")
        lines.append("## Recomendaciones")
        lines.append(
            "1. Subir estados financieros (balance, resultados, flujo) de los últimos 2 años."
        )
        lines.append(
            "2. Proveer historial de cartera y puntualidad de pagos (referencias de proveedores/buró)."
        )
        lines.append(
            "3. Entregar sector/CIIU y detalle de actividad comercial (productos/servicios, canales)."
        )
        lines.append(
            "4. Adjuntar referencias comerciales y comprobantes de ingresos (facturación/contratos)."
        )
        lines.append(
            "5. Repetir el scoring con la documentación completa para una decisión determinista."
        )

        lines.append("")
        lines.append("### Siguiente paso")
        lines.append(
            "Suba los estados financieros y/o extractos de cuentas por cobrar/pagar para completar el análisis."
        )

        return "\n".join(lines).strip()
    except Exception:
        return ""
