from __future__ import annotations

from typing import Any, Dict, List, Tuple
from dataclasses import dataclass
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from domain.enums.conversation_roles import ConversationRole
from domain.entities.agent.agent_message import AgentMessageEntity
from domain.entities.agent.agent_session import AgentSessionEntity
from infrastructure.logging.decorators import log_execution, log_performance

from . import (
    build_llm_parts,
    prepare_tools,
    invoke_tools_loop,
    enrich_company,
    maybe_update_summary,
    maybe_add_vector_context,
)
from domain.interfaces.llm import IChatLLMFactory, IChatLLM
from .markdown_postprocessor import prettify_markdown


@dataclass
class ResponseGenContext:
    llm_factory: IChatLLMFactory
    model_name: str
    agent_cfg: Any
    persona: str
    summary_text: str
    history: List[AgentMessageEntity]
    attachments_text_blocks: List[str]
    attachments_image_parts: List[Dict[str, Any]]
    user_content: str
    user_id: str
    session: AgentSessionEntity
    company_profile_uc: Any
    update_company_uc: Any | None
    risk_scoring_service: Any
    ruc_regex: Any
    current_session_id: str | None
    vector_aug_service: Any
    agent_repository: Any
    scrape_all_uc: Any | None = None
    scrape_single_factory: Any | None = None


@log_execution(include_args=False, include_result=True, log_level="INFO")
@log_performance(threshold_seconds=5.0)
async def generate_agent_response(
    *, logger, ctx: ResponseGenContext
) -> Tuple[str, bool]:
    """Genera la respuesta del agente y retorna (texto, summary_was_updated?)."""
    logger.info("[generate_agent_response] INICIANDO generación de respuesta")

    total_msgs = len(ctx.history)
    need_summary_update = (
        total_msgs >= ctx.agent_cfg.summary_every
        and total_msgs % ctx.agent_cfg.summary_every == 0
    )
    logger.debug(
        "[response_generation] start history=%s need_summary_update=%s attachments_text=%s attachments_img=%s",
        total_msgs,
        need_summary_update,
        len(ctx.attachments_text_blocks),
        len(ctx.attachments_image_parts),
    )
    try:
        llm: IChatLLM = ctx.llm_factory.create(
            model=ctx.model_name, temperature=ctx.agent_cfg.temperature
        )
        enrichment_blocks = await enrich_company(
            logger,
            ctx.company_profile_uc,
            ctx.risk_scoring_service,
            ctx.ruc_regex,
            ctx.user_content,
        )
        logger.debug(
            "[response_generation] enrichment_blocks=%s", len(enrichment_blocks)
        )
        parts = build_llm_parts(
            persona=ctx.persona,
            summary_text=ctx.summary_text,
            history=ctx.history,
            agent_cfg=ctx.agent_cfg,
            attachments_text_blocks=enrichment_blocks + ctx.attachments_text_blocks,
            attachments_image_parts=ctx.attachments_image_parts,
            user_content=ctx.user_content,
        )
        await maybe_add_vector_context(
            logger,
            vector_aug_service=ctx.vector_aug_service,
            session_id=ctx.current_session_id,
            agent_cfg=ctx.agent_cfg,
            parts=parts,
            user_content=ctx.user_content,
        )

        # Preparar herramientas
        llm, tool_map = prepare_tools(
            logger,
            llm,
            ctx.company_profile_uc,
            ctx.update_company_uc,
            ctx.risk_scoring_service,
            ctx.scrape_all_uc,
            scrape_single_factory=ctx.scrape_single_factory,
            user_text=ctx.user_content,
        )
        logger.debug("[response_generation] tools_registered=%s", len(tool_map))

        # Construcción de mensajes
        system_blocks: List[str] = []
        image_parts: List[Dict[str, Any]] = []
        for p in parts[:-1]:
            if p.get("type") == "text":
                system_blocks.append(p.get("text", ""))
            else:
                image_parts.append(p)

        user_content_list: List[dict[str, Any] | str] = []
        last = parts[-1]
        if last.get("type") == "text":
            user_content_list.append({"type": "text", "text": last.get("text", "")})
        else:
            user_content_list.append(last)  # type: ignore[arg-type]
        trailing_images = [p for p in parts if p.get("type") != "text"]
        if trailing_images:
            image_parts.extend(trailing_images)

        seen = set()
        final_images: List[Dict[str, Any]] = []
        for img in image_parts:
            marker = str(img)
            if marker in seen:
                continue
            seen.add(marker)
            final_images.append(img)
        user_content_list.extend(final_images)

        structured_messages: List[Any] = [
            SystemMessage(content="\n\n".join(system_blocks))
        ]
        if ctx.history:
            for m in ctx.history[:-1]:
                if m.role == ConversationRole.USER:
                    structured_messages.append(HumanMessage(content=m.content))
                else:
                    structured_messages.append(AIMessage(content=m.content))

        if (
            len(user_content_list) == 1
            and isinstance(user_content_list[0], dict)
            and user_content_list[0].get("type") == "text"
        ):
            structured_messages.append(
                HumanMessage(content=user_content_list[0]["text"])
            )
        else:
            structured_messages.append(HumanMessage(content=user_content_list))  # type: ignore[arg-type]
        messages: List[Any] = structured_messages

        final_response_text, collected_tool_results = await invoke_tools_loop(
            logger, llm, messages, tool_map
        )
        logger.debug(
            "[response_generation] llm_response_len=%s tool_results=%s",
            len(final_response_text or ""),
            len(collected_tool_results),
        )
        if not final_response_text and collected_tool_results:
            final_response_text = "Resultados herramientas:\n" + "\n".join(
                collected_tool_results
            )
        text = final_response_text or "(sin respuesta)"

        # Post-process
        try:
            text = prettify_markdown(text)
        except Exception:
            pass

        if need_summary_update:
            logger.debug("[response_generation] updating_summary")
            await maybe_update_summary(
                llm=llm.as_langchain(),
                summary_text=ctx.summary_text,
                history=ctx.history,
                agent_cfg=ctx.agent_cfg,
                user_id=ctx.user_id,
                session=ctx.session,
                agent_repository=ctx.agent_repository,
            )
        logger.debug("[response_generation] done response_len=%s", len(text or ""))
        return text, need_summary_update
    except Exception as e:  # pragma: no cover
        logger.exception("[response_generation] error", exc_info=True)
        return f"Error LLM: {e}", False


__all__ = ["generate_agent_response"]
