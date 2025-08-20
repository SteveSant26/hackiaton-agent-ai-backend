from __future__ import annotations

import re
import unicodedata
import uuid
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

        # Chart generation services
        self._file_upload_service = file_upload_service or FileUploadService(file_repo)
        self._chart_service = chart_generation_service or ChartGenerationService(self._file_upload_service)

        self._scrape_all_uc = social_scrape_all_uc
        self._scrape_single_factory = social_scrape_single_factory

    # --------------------------- Public API --------------------------- #
    async def execute(
        self, *, user_id: str, payload: SendMessageRequestDTO
    ) -> SendMessageResponseDTO:  # type: ignore[override]
        """Main interaction entry point (high-level orchestration)."""
        print(
            f"[SendAgentMessageUseCase.execute] INICIANDO - user_id={user_id}, content={payload.content[:100]}..."
        )
        self.logger.info(f"[execute] Starting message processing for user_id={user_id}")

        # 1. Validación y sesión
        print("[SendAgentMessageUseCase] Paso 1: Preparando sesión...")
        session = await self._exec_step_prepare_session(user_id, payload)
        print(f"[SendAgentMessageUseCase] Sesión preparada: {session.session_id}")
        
        # 2. Adjuntos y persistencia del mensaje de usuario
        print("[SendAgentMessageUseCase] Paso 2: Procesando mensaje de usuario...")
        txt_blocks, img_parts, user_msg = await self._exec_step_user_message(
            user_id, session, payload
        )
        print(f"[SendAgentMessageUseCase] Mensaje procesado: {len(txt_blocks)} bloques de texto")
        
        # 2b. Detectar handles sociales y enriquecer contexto con footprints
        print("[SendAgentMessageUseCase] Paso 2b: Buscando handles sociales...")
        social_context = await self._maybe_scrape_social_from_text(payload.content)
        if social_context:
            txt_blocks.extend(social_context)
            print(f"[SendAgentMessageUseCase] Encontrados {len(social_context)} contextos sociales")
        
        # 3. Historial + contexto
        print("[SendAgentMessageUseCase] Paso 3: Preparando contexto...")
        history, persona, summary_text = await self._exec_step_context(session, user_id)
        print(f"[SendAgentMessageUseCase] Contexto preparado: {len(history)} mensajes en historial")
        
        # 3b. Intentar actualizar la compañía con hechos afirmados por el usuario
        print("[SendAgentMessageUseCase] Paso 3b: Auto-actualizando compañía...")
        try:
            await self._maybe_auto_update_company(payload.content or "", history)
            print("[SendAgentMessageUseCase] Auto-actualización completada")
        except Exception:
            # No bloquear la conversacion por fallos en enriquecimiento/actualización
            self.logger.exception("[execute.auto_update_company] failed")
            print("[SendAgentMessageUseCase] Auto-actualización falló (continuando...)")
            
        # 4. Generar respuesta LLM
        print("[SendAgentMessageUseCase] Paso 4: Generando respuesta con LLM...")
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
        )
        print("[SendAgentMessageUseCase] Paso 4: Llamando a generate_agent_response...")
        response_text, _ = await generate_agent_response(logger=self.logger, ctx=ctx)
        print(f"[SendAgentMessageUseCase] Respuesta generada: {len(response_text)} caracteres")
        
        # 4.5. Generar gráficos automáticamente si hay 2+ compañías
        print("[SendAgentMessageUseCase] Paso 4.5: Verificando si generar gráficos...")
        chart_urls = await self._maybe_generate_charts(user_id, session, history)
        if chart_urls:
            print(f"[SendAgentMessageUseCase] Generados {len(chart_urls)} gráficos")
            # Agregar los gráficos al final del mensaje del agente
            chart_markdown = self._format_charts_markdown(chart_urls)
            response_text = f"{response_text}\n\n{chart_markdown}"
        else:
            print("[SendAgentMessageUseCase] No se generaron gráficos")
        
        # 5. Persistir respuesta del agente
        print("[SendAgentMessageUseCase] Paso 5: Persistiendo respuesta del agente...")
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
        self, user_id: str, session: AgentSessionEntity, history: List[AgentMessageEntity]
    ) -> List[str]:
        """
        Detecta si hay 2+ compañías en la sesión y genera gráficos comparativos.
        
        Returns:
            Lista de URLs de gráficos generados
        """
        try:
            # Obtener todas las compañías detectadas en la sesión
            companies_data = await self._get_session_companies_data(user_id, session.session_id)
            
            if len(companies_data) >= 2:
                self.logger.info(
                    f"Detectadas {len(companies_data)} compañías en sesión {session.session_id}. Generando gráficos..."
                )
                
                # Obtener user DTO (necesario para file upload service)
                from dtos.response.user.user_response import UserBaseResponseDTO
                
                # Crear un DTO básico del usuario (en un escenario real, obtendrías esto de la DB)
                user_dto = UserBaseResponseDTO(
                    user_id=user_id,
                    username=f"user_{user_id}",  # Fallback si no tenemos los datos reales
                    email=f"user_{user_id}@system.local",
                    is_active=True,
                    role="user"
                )
                
                # Generar gráficos
                chart_urls = await self._chart_service.generate_companies_comparison_charts(
                    companies_data=companies_data,
                    session_id=session.session_id,
                    current_user=user_dto
                )
                
                return chart_urls
            
            return []
            
        except Exception as e:
            self.logger.error(f"Error generando gráficos automáticos: {e}")
            return []
    
    async def _get_session_companies_data(self, user_id: str, session_id: str) -> List[Dict[str, Any]]:
        """
        Extrae datos de compañías de todos los mensajes de la sesión.
        
        Returns:
            Lista de datos de compañías con sus métricas
        """
        try:
            # Obtener todos los mensajes de la sesión
            messages = await self.agent_repository.list_messages(
                user_id=user_id, session_id=session_id, limit=None
            )
            
            # Extraer texto de todos los mensajes
            corpus = "\n".join(msg.content or "" for msg in messages)
            
            # Encontrar RUCs únicos
            rucs = self._extract_unique_rucs_from_text(corpus)
            
            companies_data = []
            
            # Para cada RUC, obtener los datos completos de la compañía
            for ruc in rucs[:10]:  # Límite de 10 compañías para evitar sobrecarga
                try:
                    if self._company_profile_uc:
                        company_dto = await self._company_profile_uc.execute(ruc)
                        company_dict = company_dto.model_dump()
                        
                        # Agregar datos de scoring si está disponible
                        if self._risk_scoring_service:
                            risk_data = self._risk_scoring_service.compute({"company": {"tax_id": ruc}})
                            company_dict["risk_scoring"] = risk_data
                        
                        companies_data.append(company_dict)
                    
                except Exception as e:
                    self.logger.warning(f"Error obteniendo datos de compañía {ruc}: {e}")
                    # Agregar datos básicos aunque falle la obtención completa
                    companies_data.append({
                        "tax_id": ruc,
                        "business_name": f"Empresa RUC {ruc}",
                        "error": str(e)
                    })
            
            return companies_data
            
        except Exception as e:
            self.logger.error(f"Error obteniendo datos de compañías de sesión: {e}")
            return []
    
    def _extract_unique_rucs_from_text(self, text: str) -> List[str]:
        """Extrae RUCs únicos del texto validando formato básico."""
        found = self._ruc_regex.findall(text or "")
        seen = set()
        ordered: List[str] = []
        
        for ruc in found:
            if ruc not in seen and self._basic_validate_ruc(ruc):
                seen.add(ruc)
                ordered.append(ruc)
                
        return ordered
    
    def _basic_validate_ruc(self, ruc: str) -> bool:
        """Validación básica de formato RUC."""
        return (
            len(ruc) == 13
            and ruc.isdigit()
            and not ruc.startswith("00")
            and not ruc.endswith("000")
        )
    
    def _format_charts_markdown(self, chart_urls: List[str]) -> str:
        """Formatea las URLs de gráficos como markdown para mostrar en el chat."""
        if not chart_urls:
            return ""
        
        markdown_parts = [
            "\n---\n",
            "## 📊 Análisis Gráfico Comparativo\n",
            "He generado gráficos comparativos automáticamente al detectar múltiples compañías en la conversación:\n"
        ]
        
        for i, url in enumerate(chart_urls, 1):
            chart_name = self._get_chart_name(i)
            markdown_parts.append(f"\n### {chart_name}\n")
            markdown_parts.append(f"![{chart_name}]({url})\n")
        
        return "".join(markdown_parts)
    
    def _get_chart_name(self, chart_number: int) -> str:
        """Obtiene un nombre descriptivo para cada gráfico."""
        names = {
            1: "🎯 Comparación de Riesgo y Experiencia",
            2: "💼 Métricas Financieras y Sectoriales", 
            3: "📈 Análisis General de Compañías",
            4: "🏭 Distribución por Sectores"
        }
        return names.get(chart_number, f"📊 Gráfico {chart_number}")

    # --------------------------- Company auto-update helpers --------------------------- #
    def _clean_value(self, val: str) -> str:
        val = (val or "").strip()
        # Remove surrounding quotes and trailing punctuation
        val = val.strip("\"'“”’").strip()
        val = re.sub(r"\s+$", "", val)
        val = re.sub(r"[\s]*[\.;,:)]$", "", val)
        return val.strip()

    def _extract_company_updates_from_text(self, text: str) -> Dict[str, Any]:
        """Extrae de forma heurística campos actualizables de CompanyEntity desde texto natural.

        Ejemplos soportados:
        - "el tipo de la empresa es X" -> company_type
        - "estado legal: ACTIVA" -> legal_status
        - "CIIU: Y" / "sector: Y" -> ciiu
        - "dirección: ..." -> address
        - "razón social: ..." / "nombre de la empresa: ..." -> business_name
        - "representante legal: ..." -> representative
        - "fecha de constitución: 2020-05-01" -> incorporation_date
        """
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
                # CIIU con o sin letra, con separadores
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
        """Normaliza valores comunes: alias de estado legal y códigos CIIU."""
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

        # legal_status normalization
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
            # try exact map, else default to upper
            norm["legal_status"] = status_map.get(key, raw.upper())

        # ciiu normalization
        if "ciiu" in norm and isinstance(norm["ciiu"], str):
            code = norm["ciiu"].upper().strip()
            # Remove spaces and dots/hyphens
            code = re.sub(r"[\s\.-]+", "", code)
            # Sometimes users add words, keep only alphanumerics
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
            await self._update_company_uc.execute(ruc, updates)  # type: ignore[union-attr]
        except Exception:
            self.logger.exception(
                "[auto_update_company] update_failed ruc=%s keys=%s",
                ruc,
                list(updates.keys()),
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
