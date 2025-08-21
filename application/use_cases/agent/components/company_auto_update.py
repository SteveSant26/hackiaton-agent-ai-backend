"""Company auto-update components for agent use cases."""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Dict, List, Optional
from application.mixins.logging_mixin import LoggingMixin
from application.use_cases.company.update_company_by_ruc import UpdateCompanyByRucUseCase
from domain.entities.agent.agent_message import AgentMessageEntity


class CompanyAutoUpdateHandler(LoggingMixin):
    """Handles automatic company information extraction and updates from user messages."""
    
    def __init__(
        self,
        update_company_uc: Optional[UpdateCompanyByRucUseCase] = None,
    ):
        self.update_company_uc = update_company_uc
        self.ruc_regex = re.compile(r"\b(\d{13})\b")

    async def maybe_auto_update_company(
        self, user_text: str, history: List[AgentMessageEntity]
    ) -> None:
        """Automatically update company information from user messages."""
        if not self.update_company_uc:
            return
            
        ruc = self._find_ruc_in_text_or_history(user_text, history)
        if not ruc:
            self.logger.debug("[auto_update_company] no_ruc_found")
            return
            
        updates = self.extract_company_updates_from_text(user_text)
        if not updates:
            self.logger.debug("[auto_update_company] no_updates_extracted ruc=%s", ruc)
            return
            
        try:
            self.logger.debug(
                "[auto_update_company] applying_updates ruc=%s keys=%s",
                ruc,
                list(updates.keys()),
            )
            await self.update_company_uc.execute(ruc, updates)
        except Exception:
            self.logger.exception(
                "[auto_update_company] update_failed ruc=%s keys=%s",
                ruc,
                list(updates.keys()),
            )

    def extract_company_updates_from_text(self, text: str) -> Dict[str, Any]:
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

    def _clean_value(self, val: str) -> str:
        """Clean extracted value by removing quotes and trailing punctuation."""
        val = (val or "").strip()
        # Remove surrounding quotes and trailing punctuation
        val = val.strip('"\'""\'').strip()
        val = re.sub(r"\s+$", "", val)
        val = re.sub(r"[\s]*[\.;,:)]$", "", val)
        return val.strip()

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
        """Find RUC in current text or message history."""
        if text:
            m = self.ruc_regex.search(text)
            if m:
                return m.group(1)
        for msg in reversed(history or []):
            if not getattr(msg, "content", None):
                continue
            m = self.ruc_regex.search(msg.content)
            if m:
                return m.group(1)
        return None
