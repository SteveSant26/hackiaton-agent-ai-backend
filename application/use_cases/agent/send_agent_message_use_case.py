from __future__ import annotations

import datetime
import re
import uuid
from typing import Any, Dict, List, Optional, Tuple

from beanie import PydanticObjectId
from bson import ObjectId
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_openai import ChatOpenAI  # type: ignore

from application.agent.tools import (
    build_company_profile_tool,
)  # legacy import (may be removed)
from application.services.attachment_processing_service import (
    AttachmentProcessingService,
)
from application.services.risk_scoring_service import RiskScoringService
from application.services.vector_augmentation_service import VectorAugmentationService
from application.use_cases.base_use_case import BaseUseCase
from application.use_cases.company.get_company_by_ruc import GetCompanyByRucUseCase
from domain.entities.agent.agent_message import AgentMessageEntity
from domain.entities.agent.agent_session import AgentSessionEntity
from domain.enums.conversation_roles import ConversationRole
from domain.exceptions import DomainException
from domain.repositories.agent_repository import IAgentRepository
from dtos.request.agent.send_message_request import SendMessageRequestDTO
from dtos.response.agent.message_models import AgentMessageDTO, SendMessageResponseDTO
from infrastructure.core.settings_config import settings
from infrastructure.db.beanie_models.file_document import FileDocument

from .components.persona_summary import resolve_persona_and_summary
from .components.prompt_builder import build_llm_parts
from .components.summary_updater import maybe_update_summary
from .components.tool_preparation import prepare_tools
from .components.tool_execution import invoke_tools_loop
from .components.company_enrichment import enrich_company
from .components.attachments_handler import gather_attachments
from .components.persistence import (
    persist_user_message,
    persist_agent_message,
)


# imported from common.text_utils
class SendAgentMessageUseCase(
    BaseUseCase,
):
    def __init__(
        self,
        agent_repository: IAgentRepository,
        company_profile_uc: Optional[GetCompanyByRucUseCase] = None,
        risk_scoring_service: Optional[RiskScoringService] = None,
        file_repo=None,  # Add file_repo as an optional dependency
    ) -> None:
        super().__init__()
        self.agent_repository = agent_repository
        self.openai_model = settings.agent_settings.model_name
        self._attachments_service = AttachmentProcessingService()
        self._vector_aug = VectorAugmentationService()
        self._company_profile_uc = company_profile_uc
        self._risk_scoring_service = risk_scoring_service or RiskScoringService()
        self._ruc_regex = re.compile(r"\b(\d{13})\b")
        self._current_session_id: Optional[str] = None  # type: ignore[attr-defined]
        self._file_repo = file_repo  # Initialize _file_repo

    # --------------------------- Public API --------------------------- #
    async def execute(
        self, *, user_id: str, payload: SendMessageRequestDTO
    ) -> SendMessageResponseDTO:  # type: ignore[override]
        """Main interaction entry point."""
        session_id = payload.session_id
        content = payload.content
        self.logger.debug(
            "[execute] start user_id=%s session_id=%s content_len=%s file_ids=%s",
            user_id,
            session_id,
            len(content or ""),
            len(payload.file_ids or []),
        )
        self._validate_message(content)
        session = await self._get_session(user_id, session_id)
        self.logger.info(
            "[SendAgentMessageUseCase] user_id=%s session_id=%s", user_id, session_id
        )
        self._current_session_id = session.session_id  # type: ignore[attr-defined]
        txt_blocks, img_parts = await gather_attachments(
            self.logger,
            self._attachments_service,
            self._vector_aug,
            self._current_session_id,
            user_id,
            payload.file_ids or [],
            lambda u, f: self._user_owns_file(u, f),
        )
        user_msg = await persist_user_message(
            self.logger,
            self.agent_repository,
            session.session_id,
            user_id,
            payload.content,
            payload.file_ids or [],
        )
        # Marcar uso de archivos en la sesión (denormalización)
        try:
            if payload.file_ids and self._file_repo is not None:
                await self._file_repo.add_session_usage(  # type: ignore[union-attr]
                    user_id,
                    payload.file_ids,
                    session.session_id,
                )
        except Exception:  # pragma: no cover - no debe interrumpir flujo
            self.logger.warning(
                "[SendAgentMessageUseCase] add_session_usage_failed session_id=%s file_count=%s",
                session.session_id,
                len(payload.file_ids or []),
            )
        agent_cfg = settings.agent_settings
        # Recuperar todo el historial para proveer máximo contexto (optimizable con summary)
        history = await self.agent_repository.list_messages(
            user_id=user_id,
            session_id=session.session_id,
            limit=None,
        )
        persona, summary_text = resolve_persona_and_summary(session)
        self.logger.debug(
            "[execute] persona_resolved persona_len=%s summary_len=%s history_msgs=%s",
            len(persona or ""),
            len(summary_text or ""),
            len(history),
        )
        response_text = await self._generate_response(
            agent_cfg,
            persona,
            summary_text,
            history,
            txt_blocks,
            img_parts,
            payload.content,
            user_id,
            session,
        )
        agent_msg = await persist_agent_message(
            self.logger,
            self.agent_repository,
            session.session_id,
            user_id,
            response_text,
        )
        self.logger.debug(
            "[execute] agent_message_persisted id=%s len=%s",
            agent_msg.message_id,
            len(agent_msg.content or ""),
        )
        # Intentar refrescar título autogenerado (puede generarse al añadir mensajes)
        session_title = session.title
        try:
            refreshed = await self.agent_repository.get_session(session.session_id)  # type: ignore
            if refreshed and getattr(refreshed, "title", None):
                session_title = refreshed.title
                self.logger.debug(
                    "[execute] session_title_refreshed new_title_len=%s",
                    len(session_title or ""),
                )
        except Exception:
            self.logger.exception(
                "[execute] failed_refresh_session_title", exc_info=True
            )
        self.logger.info(
            "[execute] completed session_id=%s user_msg_id=%s agent_msg_id=%s title_len=%s",  # noqa: E501
            session.session_id,
            user_msg.message_id,
            agent_msg.message_id,
            len(session_title or ""),
        )
        return self._format_result(
            session.session_id, user_msg, agent_msg, session_title
        )

    # --------------------------- Execute Helpers (extracted) --------------------------- #
    def _validate_message(self, content: str) -> None:
        if not content or not content.strip():
            raise DomainException("Mensaje vacío", 400, "empty_message")
        self.logger.debug(
            "[_validate_message] content_valid length=%s", len(content or "")
        )

    async def _get_session(
        self, user_id: str, session_id: Optional[str]
    ) -> AgentSessionEntity:
        if session_id is None:
            session_id = uuid.uuid4().hex
        self.logger.debug(
            "[_get_session] resolving_session user_id=%s session_id=%s",
            user_id,
            session_id,
        )
        sess = await self.agent_repository.get_or_create_session(
            user_id=user_id, session_id=session_id
        )
        self.logger.debug(
            "[_get_session] resolved session_id=%s title_len=%s",
            sess.session_id,
            len(getattr(sess, "title", "") or ""),
        )
        return sess

    # _gather_attachments moved to components.attachments_handler.gather_attachments

    async def _persist_user_message(
        self, session_id: str, user_id: str, content: str, file_ids: List[str]
    ) -> AgentMessageEntity:
        self.logger.debug(
            "[_persist_user_message] session_id=%s content_len=%s file_ids=%s",
            session_id,
            len(content or ""),
            len(file_ids or []),
        )
        # moved to components.persistence.persist_user_message
        return await persist_user_message(
            self.logger,
            self.agent_repository,
            session_id,
            user_id,
            content,
            file_ids,
        )

    async def _persist_agent_message(
        self, session_id: str, user_id: str, content: str
    ) -> AgentMessageEntity:
        self.logger.debug(
            "[_persist_agent_message] session_id=%s content_len=%s",
            session_id,
            len(content or ""),
        )
        # moved to components.persistence.persist_agent_message
        return await persist_agent_message(
            self.logger, self.agent_repository, session_id, user_id, content
        )

    async def _generate_response(
        self,
        agent_cfg,
        persona: str,
        summary_text: str,
        history: List[AgentMessageEntity],
        attachments_text_blocks: List[str],
        attachments_image_parts: List[Dict[str, Any]],
        user_content: str,
        user_id: str,
        session: AgentSessionEntity,
    ) -> str:
        total_msgs = len(history)
        need_summary_update = (
            total_msgs >= agent_cfg.summary_every
            and total_msgs % agent_cfg.summary_every == 0
        )
        self.logger.debug(
            "[_generate_response] start history=%s need_summary_update=%s attachments_text=%s attachments_img=%s",  # noqa: E501
            total_msgs,
            need_summary_update,
            len(attachments_text_blocks),
            len(attachments_image_parts),
        )
        try:
            llm = ChatOpenAI(model=self.openai_model, temperature=agent_cfg.temperature)
            enrichment_blocks = await enrich_company(
                self.logger,
                self._company_profile_uc,
                self._risk_scoring_service,
                self._ruc_regex,
                user_content,
            )
            self.logger.debug(
                "[_generate_response] enrichment_blocks=%s", len(enrichment_blocks)
            )
            # Construir mensajes estructurados: System + historial resumido + attachments + nuevo mensaje
            parts = build_llm_parts(
                persona=persona,
                summary_text=summary_text,
                history=history,
                agent_cfg=agent_cfg,
                attachments_text_blocks=enrichment_blocks + attachments_text_blocks,
                attachments_image_parts=attachments_image_parts,
                user_content=user_content,
            )
            llm, tool_map = prepare_tools(self.logger, llm, self._company_profile_uc)
            self.logger.debug("[_generate_response] tools_registered=%s", len(tool_map))
            await self._maybe_add_vector_context(agent_cfg, parts, user_content)
            # Convertimos la lista 'parts' (cada dict text) en un solo bloque system y luego añadimos historial individual
            system_blocks = []
            # All system/context blocks except the final user content block
            for p in parts[:-1]:
                if p.get("type") == "text":
                    system_blocks.append(p.get("text", ""))
            system_prompt = "\n\n".join(system_blocks)
            structured_messages: List[Any] = [SystemMessage(content=system_prompt)]
            # Añadir historial previo como mensajes user/assistant individuales
            for m in history:
                role = m.role
                if role == ConversationRole.USER:
                    structured_messages.append(HumanMessage(content=m.content))
                else:
                    structured_messages.append(AIMessage(content=m.content))
            # Finalmente el nuevo mensaje del usuario
            structured_messages.append(HumanMessage(content=parts[-1]["text"]))
            messages: List[Any] = structured_messages
            final_response_text, collected_tool_results = await invoke_tools_loop(
                self.logger, llm, messages, tool_map
            )
            self.logger.debug(
                "[_generate_response] llm_response_len=%s tool_results=%s",
                len(final_response_text or ""),
                len(collected_tool_results),
            )
            if not final_response_text and collected_tool_results:
                final_response_text = "Resultados herramientas:\n" + "\n".join(
                    collected_tool_results
                )
            text = final_response_text or "(sin respuesta)"
            if need_summary_update:
                self.logger.debug("[_generate_response] updating_summary")
                await maybe_update_summary(
                    llm=llm,
                    summary_text=summary_text,
                    history=history,
                    agent_cfg=agent_cfg,
                    user_id=user_id,
                    session=session,
                )
            self.logger.debug(
                "[_generate_response] done response_len=%s", len(text or "")
            )
            return text
        except Exception as e:  # pragma: no cover
            self.logger.exception("[_generate_response] error", exc_info=True)
            return f"Error LLM: {e}"

    def _prepare_tools(self, llm):  # Deprecated: left for backward compatibility
        return prepare_tools(self.logger, llm, self._company_profile_uc)

    async def _maybe_add_vector_context(self, agent_cfg, parts, user_content):
        if agent_cfg.enable_vector_store:
            vr = await self._vector_aug.retrieve(self._current_session_id, user_content)  # type: ignore[attr-defined]
            if vr:
                parts.insert(
                    1, {"type": "text", "text": "[Contexto recuperado]\n" + vr}
                )
                self.logger.debug(
                    "[_maybe_add_vector_context] added_context_chars=%s",
                    len(vr or ""),
                )

    async def _invoke_tools_loop(self, llm, messages, tool_map):  # Deprecated wrapper
        return await invoke_tools_loop(self.logger, llm, messages, tool_map)

    def _format_result(
        self,
        session_id: str,
        user_msg: AgentMessageEntity,
        agent_msg: AgentMessageEntity,
        title: Optional[str],
    ) -> SendMessageResponseDTO:
        return SendMessageResponseDTO(
            session_id=session_id,
            title=(title or ""),
            user_message=AgentMessageDTO(
                id=user_msg.message_id or "",
                role="user",
                content=user_msg.content,
                created_at=user_msg.created_at.isoformat(),
                file_ids=user_msg.file_ids,
            ),
            agent_message=AgentMessageDTO(
                id=agent_msg.message_id or "",
                role="agent",
                content=agent_msg.content,
                created_at=agent_msg.created_at.isoformat(),
                file_ids=[],
            ),
        )

    async def _user_owns_file(self, user_id: str, file_id: str) -> bool:
        try:
            user_obj_id = (
                ObjectId(user_id) if not isinstance(user_id, ObjectId) else user_id
            )
            file_obj_id = (
                ObjectId(file_id) if not isinstance(file_id, ObjectId) else file_id
            )
            doc = await FileDocument.find_one(FileDocument.file_id == file_obj_id)
            if not doc:
                self.logger.warning(
                    "[_user_owns_file] file_not_found file_id=%s user_id=%s",
                    file_id,
                    user_id,
                )
                return False

            owner = doc.owner_id == user_obj_id
            return owner
        except Exception:
            self.logger.exception(
                "[_user_owns_file] error file_id=%s user_id=%s",
                file_id,
                user_id,
                exc_info=True,
            )
            return False

    async def _maybe_enrich_company(
        self, user_content: str
    ) -> List[str]:  # Deprecated wrapper
        return await enrich_company(
            self.logger,
            self._company_profile_uc,
            self._risk_scoring_service,
            self._ruc_regex,
            user_content,
        )
