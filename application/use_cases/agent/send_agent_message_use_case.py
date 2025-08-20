from __future__ import annotations

import re
import uuid
from typing import Any, Dict, List, Optional, Callable

from domain.interfaces.llm import IChatLLMFactory

from application.services.attachment_processing_service import (
    AttachmentProcessingService,
)
from application.services.risk_scoring_service import RiskScoringService
from application.services.vector_augmentation_service import VectorAugmentationService
from application.use_cases.base_use_case import BaseUseCase
from application.use_cases.company.get_company_by_ruc import GetCompanyByRucUseCase
from application.use_cases.company.update_company_by_ruc import (
    UpdateCompanyByRucUseCase,
)
from domain.entities.agent.agent_message import AgentMessageEntity
from domain.entities.agent.agent_session import AgentSessionEntity
from domain.repositories.agent_repository import IAgentRepository
from dtos.request.agent.send_message_request import SendMessageRequestDTO
from dtos.response.agent.message_models import AgentMessageDTO, SendMessageResponseDTO
from infrastructure.core.settings_config import settings
from domain.repositories.file_repository import IFileRepository

from .components import (
    resolve_persona_and_summary,
    enrich_company,
    gather_attachments,
    persist_user_message,
    persist_agent_message,
)
from .components.response_generation import generate_agent_response, ResponseGenContext
from .components.validation import validate_user_message
from application.use_cases.social.scrape_all_networks import ScrapeAllNetworks
from application.use_cases.social.scrape_single_network import ScrapeSingleNetwork
from domain.entities.social_footprint import SocialFootprint


class SendAgentMessageUseCase(
    BaseUseCase,
):
    def __init__(
        self,
        agent_repository: IAgentRepository,
        file_repo: IFileRepository,
        llm_factory: IChatLLMFactory,
        company_profile_uc: Optional[GetCompanyByRucUseCase] = None,
        update_company_uc: Optional[UpdateCompanyByRucUseCase] = None,
        risk_scoring_service: Optional[RiskScoringService] = None,
        attachment_service: Optional[AttachmentProcessingService] = None,
        social_scrape_all_uc: Optional[ScrapeAllNetworks] = None,
        social_scrape_single_factory: Optional[Callable[[str], ScrapeSingleNetwork]] = None,
    ) -> None:
        super().__init__()
        self.agent_repository = agent_repository
        self.openai_model = settings.agent_settings.model_name
        # Attachment processing service (inject or default)
        self._attachments_service = attachment_service or AttachmentProcessingService(
            file_repository=file_repo
        )
        self._vector_aug = VectorAugmentationService()
        self._company_profile_uc = company_profile_uc
        self._update_company_uc = update_company_uc
        self._risk_scoring_service = risk_scoring_service or RiskScoringService()
        self._ruc_regex = re.compile(r"\b(\d{13})\b")
        self._current_session_id: Optional[str] = None  # type: ignore[attr-defined]
        self._file_repo = file_repo  # Initialize _file_repo
        self._llm_factory = llm_factory
        
        self._scrape_all_uc = social_scrape_all_uc
        self._scrape_single_factory = social_scrape_single_factory

    # --------------------------- Public API --------------------------- #
    async def execute(
        self, *, user_id: str, payload: SendMessageRequestDTO
    ) -> SendMessageResponseDTO:  # type: ignore[override]
        """Main interaction entry point (high-level orchestration)."""
        # 1. Validación y sesión
        session = await self._exec_step_prepare_session(user_id, payload)
        # 2. Adjuntos y persistencia del mensaje de usuario
        txt_blocks, img_parts, user_msg = await self._exec_step_user_message(
            user_id, session, payload
        )
        # 2b. Detectar handles sociales y enriquecer contexto con footprints
        social_context = await self._maybe_scrape_social_from_text(payload.content)
        if social_context:
            txt_blocks.extend(social_context)
        # 3. Historial + contexto
        history, persona, summary_text = await self._exec_step_context(session, user_id)
        # 4. Generar respuesta LLM
        agent_cfg = settings.agent_settings
        ctx = ResponseGenContext(
            llm_factory=self._llm_factory,
            model_name=self.openai_model,
            agent_cfg=agent_cfg,
            persona=persona,
            summary_text=summary_text,
            history=history,
            attachments_text_blocks=txt_blocks,
            attachments_image_parts=img_parts,
            user_content=payload.content,
            user_id=user_id,
            session=session,
            company_profile_uc=self._company_profile_uc,
            update_company_uc=self._update_company_uc,
            risk_scoring_service=self._risk_scoring_service,
            ruc_regex=self._ruc_regex,
            current_session_id=self._current_session_id,
            vector_aug_service=self._vector_aug,
            agent_repository=self.agent_repository,
        )
        response_text, _ = await generate_agent_response(logger=self.logger, ctx=ctx)
        # 5. Persistir respuesta del agente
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
        # 6. Refrescar título (si se generó asíncronamente)
        session_title = await self._exec_step_refresh_title(session)
        # 7. Resultado
        return self._format_result(
            session.session_id, user_msg, agent_msg, session_title
        )

    # --------- Internal execute step helpers (single responsibility each) --------- #
    async def _exec_step_prepare_session(
        self, user_id: str, payload: SendMessageRequestDTO
    ) -> AgentSessionEntity:
        self.logger.debug(
            "[execute.prepare_session] user_id=%s session_id=%s",
            user_id,
            payload.session_id,
        )
        validate_user_message(payload.content, min_len=1, max_len=8000)
        # Obtener o crear la sesión
        session = await self._get_session(user_id, payload.session_id)

        self._current_session_id = session.session_id  # type: ignore[attr-defined]
        return session

    async def _exec_step_user_message(
        self, user_id: str, session: AgentSessionEntity, payload: SendMessageRequestDTO
    ) -> tuple[List[str], List[Dict[str, Any]], AgentMessageEntity]:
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
        await self._exec_step_mark_file_usage(user_id, session, payload.file_ids)
        return txt_blocks, img_parts, user_msg

    async def _exec_step_mark_file_usage(
        self, user_id: str, session: AgentSessionEntity, file_ids: Optional[List[str]]
    ) -> None:
        if not file_ids or not self._file_repo:
            return
        try:  # pragma: no branch - simple attempt
            await self._file_repo.add_session_usage(  # type: ignore[union-attr]
                user_id, file_ids, session.session_id
            )
        except Exception:  # pragma: no cover
            self.logger.warning(
                "[execute.mark_file_usage] failed session_id=%s file_count=%s",
                session.session_id,
                len(file_ids or []),
            )

    async def _exec_step_context(
        self, session: AgentSessionEntity, user_id: str
    ) -> tuple[List[AgentMessageEntity], str, str]:
        history = await self.agent_repository.list_messages(
            user_id=user_id, session_id=session.session_id, limit=None
        )
        persona, summary_text = resolve_persona_and_summary(session)
        self.logger.debug(
            "[execute.context] persona_len=%s summary_len=%s history_msgs=%s",
            len(persona or ""),
            len(summary_text or ""),
            len(history),
        )
        return history, persona, summary_text

    # --------------------------- Social scraping helpers --------------------------- #
    def _update_ids_from_patterns(
        self, ids: Dict[str, str], text: str, patterns: Dict[str, str]
    ) -> None:
        text = text or ""
        for platform, pat in patterns.items():
            if platform in ids:
                continue
            m = re.search(pat, text, flags=re.IGNORECASE)
            if m and m.group(1):
                ids[platform] = m.group(1).lstrip("@")

    def _extract_social_identifiers(self, text: str) -> Dict[str, str]:
        """Detecta identificadores de redes desde texto libre.

        Soporta patrones básicos: urls y prefijos de plataforma.
        """
        if not text:
            return {}
        text = text.strip()
        ids: Dict[str, str] = {}
        # URLs
        url_patterns = {
            "instagram": r"https?://(?:www\.)?instagram\.com/([A-Za-z0-9_.]+)/?",
            "tiktok": r"https?://(?:www\.)?tiktok\.com/@([A-Za-z0-9_.]+)/?",
            "facebook": r"https?://(?:www\.)?facebook\.com/([A-Za-z0-9_.]+)/?",
            "linkedin": r"https?://(?:www\.)?linkedin\.com/company/([A-Za-z0-9_.-]+)/?",
            "x": r"https?://(?:www\.)?(?:x|twitter)\.com/([A-Za-z0-9_]+)/?",
        }
        self._update_ids_from_patterns(ids, text, url_patterns)
        # Prefijos simples tipo: ig: user, fb: page, li: company, tt: user, x: user
        pref_map = {
            "instagram": r"(?:instagram|ig)\s*:\s*([A-Za-z0-9_.@-]+)",
            "facebook": r"(?:facebook|fb)\s*:\s*([A-Za-z0-9_.@-]+)",
            "linkedin": r"(?:linkedin|li)\s*:\s*([A-Za-z0-9_.@-]+)",
            "tiktok": r"(?:tiktok|tt)\s*:\s*([A-Za-z0-9_.@-]+)",
            "x": r"(?:x|twitter)\s*:\s*([A-Za-z0-9_.@-]+)",
        }
        self._update_ids_from_patterns(ids, text, pref_map)
        # Fallback: @user + palabras clave
        at_user = re.search(r"@([A-Za-z0-9_.-]{2,})", text)
        if at_user:
            text_lower = text.lower()
            fallback_keywords = {
                "instagram": ["instagram", "ig"],
                "tiktok": ["tiktok", "tt"],
                "facebook": ["facebook", "fb"],
                "linkedin": ["linkedin", "li"],
                "x": ["x", "twitter"],
            }
            for platform, keywords in fallback_keywords.items():
                if platform not in ids and any(k in text_lower for k in keywords):
                    ids[platform] = at_user.group(1)
                    break
        return ids

    async def _maybe_scrape_social_from_text(self, text: str) -> List[str]:
        """Si el usuario provee handles, ejecuta scraping y devuelve bloques de texto
        concisos para enriquecer el contexto del LLM.
        """
        ids = self._extract_social_identifiers(text or "")
        if not ids:
            return []
        footprints = await self._fetch_footprints(ids)
        return [self._footprint_to_text(fp) for fp in footprints]

    async def _fetch_footprints(self, ids: Dict[str, str]) -> List[SocialFootprint]:
        try:
            if self._scrape_all_uc is not None:
                return await self._scrape_all_uc.execute(ids)
            if self._scrape_single_factory is not None:
                results: List[SocialFootprint] = []
                for platform, ident in ids.items():
                    uc = self._scrape_single_factory(platform)
                    results.append(await uc.execute({"identifier": ident}))
                return results
        except Exception:
            self.logger.exception("[social] scraping failed")
        return []

    def _footprint_to_text(self, fp: SocialFootprint) -> str:
        status = "ok" if fp.ok else f"error={fp.error}"
        data = fp.data or {}
        keys = [
            "followers",
            "following",
            "posts_per_week",
            "days_since_last_post",
            "median_views_per_follower",
            "company_name",
            "website_domain",
        ]
        summary = " ".join(
            f"{k}={data.get(k)}" for k in keys if k in data and data.get(k) is not None
        )
        return f"[social:{fp.platform}] id={fp.identifier} {status} {summary}".strip()

    async def _exec_step_refresh_title(
        self, session: AgentSessionEntity
    ) -> Optional[str]:
        title = session.title
        try:
            refreshed = await self.agent_repository.get_session(session.session_id)  # type: ignore
            if refreshed and getattr(refreshed, "title", None):
                title = refreshed.title
                self.logger.debug(
                    "[execute.refresh_title] new_title_len=%s", len(title or "")
                )
        except Exception:  # pragma: no cover
            self.logger.exception(
                "[execute.refresh_title] failed session_id=%s", session.session_id
            )
        return title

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
        """Verifica pertenencia usando solo el repositorio (sin tocar modelos Beanie)."""
        if not self._file_repo:
            return False
        try:
            entity = await self._file_repo.get_file_by_id(file_id)  # type: ignore[arg-type]
            if not entity:
                self.logger.warning(
                    "[_user_owns_file] file_not_found file_id=%s user_id=%s",
                    file_id,
                    user_id,
                )
                return False
            return str(getattr(entity, "owner_id", "")) == str(user_id)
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
