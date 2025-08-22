from __future__ import annotations

import re
import unicodedata
from typing import Any, Dict, List, Optional, Callable

from domain.interfaces.llm import IChatLLMFactory

from application.services.attachment_processing_service import (
    AttachmentProcessingService,
)
from application.services.risk_scoring_service import RiskScoringService
from application.services.vector_augmentation_service import VectorAugmentationService
from application.services.chart_generation_service import ChartGenerationService
from application.services.file_upload_service import FileUploadService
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
    gather_attachments,
    persist_user_message,
    persist_agent_message,
    SocialScrapingHandler,
    ChartGenerationHandler,
    CompanyAutoUpdateHandler,
    SessionManager,
)
from .components.response_generation import generate_agent_response, ResponseGenContext
from .components.validation import validate_user_message
from .components.company_enrichment import enrich_company
from application.use_cases.social.scrape_all_networks import ScrapeAllNetworks
from application.use_cases.social.scrape_single_network import ScrapeSingleNetwork


class SendAgentMessageUseCase(BaseUseCase):
    def __init__(
        self,
        agent_repository: IAgentRepository,
        file_repo: IFileRepository,
        llm_factory: IChatLLMFactory,
        company_profile_uc: Optional[GetCompanyByRucUseCase] = None,
        update_company_uc: Optional[UpdateCompanyByRucUseCase] = None,
        risk_scoring_service: Optional[RiskScoringService] = None,
        attachment_service: Optional[AttachmentProcessingService] = None,
        chart_generation_service: Optional[ChartGenerationService] = None,
        file_upload_service: Optional[FileUploadService] = None,
        social_scrape_all_uc: Optional[ScrapeAllNetworks] = None,
        social_scrape_single_factory: Optional[
            Callable[[str], ScrapeSingleNetwork]
        ] = None,
    ) -> None:
        super().__init__()
        self.agent_repository = agent_repository
        self.openai_model = settings.agent_settings.model_name

        # Core services
        self._attachments_service = attachment_service or AttachmentProcessingService(
            file_repository=file_repo
        )
        self._vector_aug = VectorAugmentationService()
        self._llm_factory = llm_factory
        self._file_repo = file_repo

        # Modularized handlers
        self.session_manager = SessionManager(agent_repository, file_repo)
        self.social_handler = SocialScrapingHandler(
            social_scrape_all_uc, social_scrape_single_factory
        )
        self.company_auto_updater = CompanyAutoUpdateHandler(update_company_uc)

        # Store social scraping use case for tool preparation
        self._scrape_all_uc = social_scrape_all_uc
        # Expose the single-network factory as a private attr for tool registration in streaming
        self._scrape_single_factory = social_scrape_single_factory

        # Chart generation setup
        fu_service = file_upload_service or FileUploadService(file_repo)
        chart_service = chart_generation_service or ChartGenerationService(fu_service)
        self.chart_handler = ChartGenerationHandler(
            chart_service, company_profile_uc, risk_scoring_service, agent_repository
        )

        # Legacy services
        self._company_profile_uc = company_profile_uc
        self._update_company_uc = update_company_uc
        self._risk_scoring_service = risk_scoring_service or RiskScoringService()
        self._ruc_regex = re.compile(r"\b(\d{13})\b")
        self._current_session_id = None

    # --------------------------- Public API --------------------------- #
    async def execute(
        self, *, user_id: str, payload: SendMessageRequestDTO
    ) -> SendMessageResponseDTO:  # type: ignore[override]
        """Main interaction entry point (high-level orchestration)."""
        self.logger.info(
            "[execute] start user_id=%s content_len=%s",
            user_id,
            len(payload.content or ""),
        )

        # 1. Validación y sesión
        self.logger.debug("[execute] step=prepare_session")
        session = await self._exec_step_prepare_session(user_id, payload)
        self.logger.debug("[execute] session_ready session_id=%s", session.session_id)

        # 2. Adjuntos y persistencia del mensaje de usuario
        self.logger.debug("[execute] step=process_user_message")
        txt_blocks, img_parts, user_msg = await self._exec_step_user_message(
            user_id, session, payload
        )
        self.logger.debug(
            "[execute] user_message_processed text_blocks=%s image_parts=%s",
            len(txt_blocks),
            len(img_parts),
        )

        # 2b. Detectar handles sociales y enriquecer contexto
        self.logger.debug("[execute] step=social_handles_detection")
        social_context = await self.social_handler.maybe_scrape_social_from_text(
            payload.content
        )
        if social_context:
            txt_blocks.extend(social_context)
            self.logger.debug(
                "[execute] social_context_attached count=%s", len(social_context)
            )

        # 3. Historial + contexto
        self.logger.debug("[execute] step=prepare_context")
        history, persona, summary_text = await self._exec_step_context(session, user_id)
        self.logger.debug("[execute] context_ready history_msgs=%s", len(history))

        # 3b. Intentar actualizar la compañía con hechos afirmados por el usuario
        self.logger.debug("[execute] step=auto_update_company start")
        try:
            await self._maybe_auto_update_company(payload.content or "", history)
            self.logger.debug("[execute] step=auto_update_company done")
        except Exception:
            # No bloquear la conversacion por fallos en enriquecimiento/actualización
            self.logger.exception("[execute.auto_update_company] failed")

        # 4. Generar respuesta LLM
        self.logger.debug("[execute] step=llm_response_generation start")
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
            scrape_all_uc=self._scrape_all_uc,
            scrape_single_factory=self.social_handler.scrape_single_factory,
        )
        response_text, _ = await generate_agent_response(logger=self.logger, ctx=ctx)
        self.logger.debug(
            "[execute] llm_response_ready chars=%s", len(response_text or "")
        )

        # 4.5. Generar gráficos automáticamente si hay 2+ compañías
        self.logger.debug("[execute] step=maybe_generate_charts")
        chart_urls = await self._maybe_generate_charts(user_id, session, history)
        if chart_urls:
            self.logger.info("[execute] charts_generated count=%s", len(chart_urls))
            chart_markdown = self._format_charts_markdown(chart_urls)
            response_text = f"{response_text}\n\n{chart_markdown}"
        else:
            self.logger.debug("[execute] charts_skipped reason=not_enough_companies")

        # 5. Persistir respuesta del agente
        self.logger.debug("[execute] step=persist_agent_response")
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
        self.logger.info("[execute] done session_id=%s", session.session_id)
        return self._format_result(
            session.session_id, user_msg, agent_msg, session_title
        )

    # --------- Internal execute step helpers --------- #
    async def _exec_step_prepare_session(
        self, user_id: str, payload: SendMessageRequestDTO
    ) -> AgentSessionEntity:
        self.logger.debug(
            "[execute.prepare_session] user_id=%s session_id=%s",
            user_id,
            payload.session_id,
        )
        validate_user_message(payload.content, min_len=1, max_len=8000)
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
            user_id=user_id,
            session_id=session.session_id,
            limit=settings.agent_settings.history_limit,
        )
        persona, summary_text = resolve_persona_and_summary(session)
        self.logger.debug(
            "[execute.context] persona_len=%s summary_len=%s history_msgs=%s",
            len(persona or ""),
            len(summary_text or ""),
            len(history),
        )
        return history, persona, summary_text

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
        return await self.session_manager.get_or_create_session(user_id, session_id)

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

    # --------------------------- Chart generation helpers --------------------------- #
    async def _maybe_generate_charts(
        self,
        user_id: str,
        session: AgentSessionEntity,
        history: List[AgentMessageEntity],
    ) -> List[str]:
        try:
            companies_data = await self._get_session_companies_data(
                user_id, session.session_id
            )

            if len(companies_data) >= 2:
                self.logger.info(
                    "Detected %s companies in session %s. Generating charts...",
                    len(companies_data),
                    session.session_id,
                )
                chart_urls = await self.chart_handler.maybe_generate_charts(
                    user_id, session, []  # Empty history since we don't have it here
                )
                return chart_urls

            return []
        except Exception as e:
            self.logger.error("Error generating automatic charts: %s", e)
            return []

    async def _get_session_companies_data(
        self, user_id: str, session_id: str
    ) -> List[Dict[str, Any]]:
        try:
            messages = await self.agent_repository.list_messages(
                user_id=user_id,
                session_id=session_id,
                limit=settings.agent_settings.history_limit,
            )
            corpus = "\n".join(msg.content or "" for msg in messages)
            rucs = self._extract_unique_rucs_from_text(corpus)

            companies_data: List[Dict[str, Any]] = []
            for ruc in rucs[:10]:
                try:
                    if self._company_profile_uc:
                        company_dto = await self._company_profile_uc.execute(ruc)
                        company_dict = company_dto.model_dump()

                        if self._risk_scoring_service:
                            risk_data = self._risk_scoring_service.compute(
                                {"company": {"tax_id": ruc}}
                            )
                            company_dict["risk_scoring"] = risk_data

                        companies_data.append(company_dict)
                except Exception as e:
                    self.logger.warning("Error fetching company data %s: %s", ruc, e)
                    companies_data.append(
                        {
                            "tax_id": ruc,
                            "business_name": f"Empresa RUC {ruc}",
                            "error": str(e),
                        }
                    )

            return companies_data
        except Exception as e:
            self.logger.error("Error obtaining session companies data: %s", e)
            return []

    def _extract_unique_rucs_from_text(self, text: str) -> List[str]:
        found = self._ruc_regex.findall(text or "")
        seen = set()
        ordered: List[str] = []

        for ruc in found:
            if ruc not in seen and self._basic_validate_ruc(ruc):
                seen.add(ruc)
                ordered.append(ruc)

        return ordered

    def _basic_validate_ruc(self, ruc: str) -> bool:
        return (
            len(ruc) == 13
            and ruc.isdigit()
            and not ruc.startswith("00")
            and not ruc.endswith("000")
        )

    def _format_charts_markdown(self, chart_urls: List[str]) -> str:
        if not chart_urls:
            return ""

        markdown_parts = [
            "\n---\n",
            "## 📊 Análisis Gráfico Comparativo\n",
            "He generado gráficos comparativos automáticamente al detectar múltiples compañías en la conversación:\n",
        ]

        for i, url in enumerate(chart_urls, 1):
            chart_name = self._get_chart_name(i)
            markdown_parts.append(f"\n### {chart_name}\n")
            markdown_parts.append(f"![{chart_name}]({url})\n")

        return "".join(markdown_parts)

    def _get_chart_name(self, chart_number: int) -> str:
        names = {
            1: "🎯 Comparación de Riesgo y Experiencia",
            2: "💼 Métricas Financieras y Sectoriales",
            3: "📈 Análisis General de Compañías",
            4: "🏭 Distribución por Sectores",
        }
        return names.get(chart_number, f"📊 Gráfico {chart_number}")

    # --------------------------- Company auto-update helpers --------------------------- #
    def _clean_value(self, val: str) -> str:
        val = (val or "").strip()
        val = val.strip("\"'“”’").strip()
        val = re.sub(r"\s+$", "", val)
        val = re.sub(r"[\s]*[\.;,:)]$", "", val)
        return val.strip()

    def _extract_company_updates_from_text(self, text: str) -> Dict[str, Any]:
        if not text:
            return {}
        patterns: Dict[str, List[str]] = {
            "company_type": [
                r"(?:tipo\s+de\s+la\s+empresa|tipo\s+de\s+empresa|company\s+type)\s*(?:es|:)?\s*([^\n\r\.;:,]+)",
            ],
            "legal_status": [
                r"(?:estado\s+legal|estado\s+tributario|estado\s+de\s+la?\s+empresa|estado|situaci[óo]n|estatus|status)\s*(?:es|:)?\s*([^\n\r\.;:,]+)",
            ],
            "ciiu": [
                r"(?:ciiu|c\.?i\.?i\.?u\.?|sector)\s*(?:es|:)?\s*([A-Za-z]?[\s\.-]*\d{2,4}[A-Za-z]?)",
                r"(?:c\s*i\s*i\s*u)\s*(?:es|:)?\s*([A-Za-z]?[\s\.-]*\d{2,4}[A-Za-z]?)",
                r"(?:c\.?i\.?i\.?u\.?:?)\s*([A-Za-z]?[\s\.-]*\d{2,4}[A-Za-z]?)",
            ],
            "address": [
                r"(?:direcci[óo]n|address)\s*(?:es|:)?\s*([^\n\r]+)",
            ],
            "business_name": [
                r"(?:raz[óo]n\s+social|nombre\s+de\s+la?\s+empresa|business\s+name)\s*(?:es|:)?\s*([^\n\r]+)",
            ],
            "representative": [
                r"(?:representante\s+legal|representante)\s*(?:es|:)?\s*([^\n\r]+)",
            ],
            "incorporation_date": [
                r"(?:fecha\s+de\s+constituci[óo]n|constituci[óo]n|incorporation\s+date)\s*(?:es|:)?\s*([0-9]{4}-[0-9]{2}-[0-9]{2}|[0-9]{2}/[0-9]{2}/[0-9]{4}|[0-9]{1,2}\s+de\s+[A-Za-zÁÉÍÓÚáéíóú]+\s+de\s+[0-9]{4})",
            ],
        }

        def _match_first(regexes: List[str], source_text: str) -> Optional[str]:
            for pat in regexes:
                m = re.search(pat, source_text, flags=re.IGNORECASE)
                if m and m.group(1):
                    return self._clean_value(m.group(1))
            return None

        updates: Dict[str, Any] = {}
        for field, regs in patterns.items():
            val = _match_first(regs, text)
            if not val:
                continue
            if field in ("address", "business_name") and len(val) > 200:
                val = val[:200].rstrip()
            updates[field] = val
        return self._normalize_company_updates(updates)

    def _normalize_company_updates(self, updates: Dict[str, Any]) -> Dict[str, Any]:
        norm: Dict[str, Any] = dict(updates)

        def strip_accents(s: str) -> str:
            try:
                return "".join(
                    c
                    for c in unicodedata.normalize("NFD", s)
                    if unicodedata.category(c) != "Mn"
                )
            except Exception:
                return s

        if "legal_status" in norm and isinstance(norm["legal_status"], str):
            raw = norm["legal_status"].strip()
            key = strip_accents(raw).lower()
            key = re.sub(r"\s+", " ", key)
            EN_LIQ = "EN LIQUIDACION"
            status_map = {
                "activa": "ACTIVA",
                "activo": "ACTIVA",
                "vigente": "ACTIVA",
                "en actividad": "ACTIVA",
                "operativa": "ACTIVA",
                "habilitada": "ACTIVA",
                "suspendida": "SUSPENDIDA",
                "suspendido": "SUSPENDIDA",
                "suspension": "SUSPENDIDA",
                "inactiva": "INACTIVA",
                "inactivo": "INACTIVA",
                "cerrada": "INACTIVA",
                "cerrado": "INACTIVA",
                "sin actividad": "INACTIVA",
                "en liquidacion": EN_LIQ,
                "liquidacion": EN_LIQ,
                "liquidadose": EN_LIQ,
                "liquidandose": EN_LIQ,
                "cancelada": "CANCELADA",
                "cancelado": "CANCELADA",
                "baja": "CANCELADA",
                "dada de baja": "CANCELADA",
                "extinguida": "CANCELADA",
                "extinguido": "CANCELADA",
            }
            norm["legal_status"] = status_map.get(key, raw.upper())

        if "ciiu" in norm and isinstance(norm["ciiu"], str):
            code = norm["ciiu"].upper().strip()
            code = re.sub(r"[\s\.-]+", "", code)
            code = re.sub(r"[^A-Z0-9]", "", code)
            norm["ciiu"] = code

        return norm

    def _find_ruc_in_text_or_history(
        self, text: str, history: List[AgentMessageEntity]
    ) -> Optional[str]:
        if text:
            m = self._ruc_regex.search(text)
            if m:
                return m.group(1)
        for msg in reversed(history or []):
            if not getattr(msg, "content", None):
                continue
            m = self._ruc_regex.search(msg.content)
            if m:
                return m.group(1)
        return None

    async def _maybe_auto_update_company(
        self, user_text: str, history: List[AgentMessageEntity]
    ) -> None:
        if not self._update_company_uc:
            return
        ruc = self._find_ruc_in_text_or_history(user_text, history)
        if not ruc:
            self.logger.debug("[auto_update_company] no_ruc_found")
            return
        updates = self._extract_company_updates_from_text(user_text)
        if not updates:
            self.logger.debug("[auto_update_company] no_updates_extracted ruc=%s", ruc)
            return
        try:
            self.logger.debug(
                "[auto_update_company] applying_updates ruc=%s keys=%s",
                ruc,
                list(updates.keys()),
            )
            await self._update_company_uc.execute(ruc, updates)
        except Exception:
            self.logger.exception(
                "[auto_update_company] update_failed ruc=%s keys=%s",
                ruc,
                list(updates.keys()),
            )

    async def _user_owns_file(self, user_id: str, file_id: str) -> bool:
        if not self._file_repo:
            return False
        try:
            entity = await self._file_repo.get_file_by_id(file_id)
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
    ) -> List[str]:  # Deprecated Fwrapper
        return await enrich_company(
            self.logger,
            self._company_profile_uc,
            self._risk_scoring_service,
            self._ruc_regex,
            user_content,
        )
