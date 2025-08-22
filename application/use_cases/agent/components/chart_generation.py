"""Chart generation components for agent use cases."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional
from application.mixins.logging_mixin import LoggingMixin
from application.services.chart_generation_service import ChartGenerationService
from application.use_cases.company.get_company_by_ruc import GetCompanyByRucUseCase
from application.services.risk_scoring_service import RiskScoringService
from domain.entities.agent.agent_message import AgentMessageEntity
from domain.entities.agent.agent_session import AgentSessionEntity
from domain.repositories.agent_repository import IAgentRepository


class ChartGenerationHandler(LoggingMixin):
    """Handles automatic chart generation for company comparisons."""
    
    def __init__(
        self,
        chart_service: ChartGenerationService,
        company_profile_uc: Optional[GetCompanyByRucUseCase] = None,
        risk_scoring_service: Optional[RiskScoringService] = None,
        agent_repository: Optional[IAgentRepository] = None,
    ):
        self.chart_service = chart_service
        self.company_profile_uc = company_profile_uc
        self.risk_scoring_service = risk_scoring_service
        self.agent_repository = agent_repository
        self.ruc_regex = re.compile(r"\b(\d{13})\b")

    async def maybe_generate_charts(
        self,
        user_id: str,
        session: AgentSessionEntity,
        history: List[AgentMessageEntity],
    ) -> List[str]:
        """
        Detecta si hay 2+ compañías en la sesión y genera gráficos comparativos.

        Returns:
            Lista de URLs de gráficos generados
        """
        try:
            # Obtener todas las compañías detectadas en la sesión
            companies_data = await self._get_session_companies_data(
                user_id, session.session_id
            )

            if len(companies_data) >= 2:
                self.logger.info(
                    f"Detectadas {len(companies_data)} compañías en sesión {session.session_id}. Generando gráficos..."
                )

                # Crear un DTO básico del usuario
                from dtos.response.user.user_response import UserBaseResponseDTO
                from domain.enums.user_roles import UserRole
                
                user_dto = UserBaseResponseDTO(
                    user_id=user_id,
                    username=f"user_{user_id}",
                    email=f"user_{user_id}@system.local",
                    role=UserRole.USER
                )

                # Generar gráficos
                chart_urls = (
                    await self.chart_service.generate_companies_comparison_charts(
                        companies_data=companies_data,
                        session_id=session.session_id,
                        current_user=user_dto,
                    )
                )

                return chart_urls

            return []

        except Exception as e:
            self.logger.error(f"Error generando gráficos automáticos: {e}")
            return []

    async def _get_session_companies_data(
        self, user_id: str, session_id: str
    ) -> List[Dict[str, Any]]:
        """
        Extrae datos de compañías de todos los mensajes de la sesión.

        Returns:
            Lista de datos de compañías con sus métricas
        """
        if not self.agent_repository:
            return []
            
        try:
            # Obtener todos los mensajes de la sesión
            from infrastructure.core.settings_config import settings
            messages = await self.agent_repository.list_messages(
                user_id=user_id,
                session_id=session_id,
                limit=settings.agent_settings.history_limit,
            )

            # Extraer texto de todos los mensajes
            corpus = "\n".join(msg.content or "" for msg in messages)

            # Encontrar RUCs únicos
            rucs = self._extract_unique_rucs_from_text(corpus)

            companies_data = []

            # Para cada RUC, obtener los datos completos de la compañía
            for ruc in rucs[:10]:  # Límite de 10 compañías para evitar sobrecarga
                try:
                    if self.company_profile_uc:
                        company_dto = await self.company_profile_uc.execute(ruc)
                        company_dict = company_dto.model_dump()

                        # Agregar datos de scoring si está disponible
                        if self.risk_scoring_service:
                            risk_data = self.risk_scoring_service.compute(
                                {"company": {"tax_id": ruc}}
                            )
                            company_dict["risk_scoring"] = risk_data

                        companies_data.append(company_dict)

                except Exception as e:
                    self.logger.warning(
                        f"Error obteniendo datos de compañía {ruc}: {e}"
                    )
                    # Agregar datos básicos aunque falle la obtención completa
                    companies_data.append(
                        {
                            "tax_id": ruc,
                            "business_name": f"Empresa RUC {ruc}",
                            "error": str(e),
                        }
                    )

            return companies_data

        except Exception as e:
            self.logger.error(f"Error obteniendo datos de compañías de sesión: {e}")
            return []

    def _extract_unique_rucs_from_text(self, text: str) -> List[str]:
        """Extrae RUCs únicos del texto validando formato básico."""
        found = self.ruc_regex.findall(text or "")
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

    def format_charts_markdown(self, chart_urls: List[str]) -> str:
        """Formatea las URLs de gráficos como markdown para mostrar en el chat."""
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
        """Obtiene un nombre descriptivo para cada gráfico."""
        names = {
            1: "🎯 Comparación de Riesgo y Experiencia",
            2: "💼 Métricas Financieras y Sectoriales",
            3: "📈 Análisis General de Compañías",
            4: "🏭 Distribución por Sectores",
        }
        return names.get(chart_number, f"📊 Gráfico {chart_number}")
