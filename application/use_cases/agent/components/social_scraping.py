"""Social media scraping components for agent use cases."""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Callable
from application.mixins.logging_mixin import LoggingMixin
from application.use_cases.social.scrape_all_networks import ScrapeAllNetworks
from application.use_cases.social.scrape_single_network import ScrapeSingleNetwork
from domain.entities.social_footprint import SocialFootprint


class SocialScrapingHandler(LoggingMixin):
    """Handles social media scraping and context enrichment for agent conversations."""
    
    def __init__(
        self,
        scrape_all_uc: Optional[ScrapeAllNetworks] = None,
        scrape_single_factory: Optional[Callable[[str], ScrapeSingleNetwork]] = None,
    ):
        self.scrape_all_uc = scrape_all_uc
        self.scrape_single_factory = scrape_single_factory

    def extract_social_identifiers(self, text: str) -> Dict[str, str]:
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
            "x": r"(?:x|twitter)\s*:\s*([A-Za-z0-9_.@-]+)",
        }
        self._update_ids_from_patterns(ids, text, pref_map)
        
        # Fallback: @user + palabras clave
        at_user = re.search(r"@([A-Za-z0-9_.-]{2,})", text)
        if at_user:
            text_lower = text.lower()
            fallback_keywords = {
                "instagram": ["instagram", "ig"],
                "facebook": ["facebook", "fb"],
                "linkedin": ["linkedin", "li"],
                "x": ["x", "twitter"],
            }
            for platform, keywords in fallback_keywords.items():
                if platform not in ids and any(k in text_lower for k in keywords):
                    ids[platform] = at_user.group(1)
                    break
        return ids

    def _update_ids_from_patterns(
        self, ids: Dict[str, str], text: str, patterns: Dict[str, str]
    ) -> None:
        """Update IDs dictionary with matches from regex patterns."""
        text = text or ""
        for platform, pat in patterns.items():
            if platform in ids:
                continue
            m = re.search(pat, text, flags=re.IGNORECASE)
            if m and m.group(1):
                ids[platform] = m.group(1).lstrip("@")

    async def maybe_scrape_social_from_text(self, text: str) -> List[str]:
        """Si el usuario provee handles, ejecuta scraping y devuelve bloques de texto
        concisos para enriquecer el contexto del LLM.
        """
        ids = self.extract_social_identifiers(text or "")
        if not ids:
            return []
        footprints = await self._fetch_footprints(ids)
        return [self._footprint_to_text(fp) for fp in footprints]

    async def _fetch_footprints(self, ids: Dict[str, str]) -> List[SocialFootprint]:
        """Fetch social footprints using available scraping services."""
        try:
            if self.scrape_all_uc is not None:
                return await self.scrape_all_uc.execute(ids)
            if self.scrape_single_factory is not None:
                results: List[SocialFootprint] = []
                for platform, ident in ids.items():
                    uc = self.scrape_single_factory(platform)
                    results.append(await uc.execute({"identifier": ident}))
                return results
        except Exception:
            self.logger.exception("[social] scraping failed")
        return []

    def _footprint_to_text(self, fp: SocialFootprint) -> str:
        """Convert social footprint to concise text for LLM context."""
        status = "ok" if fp.ok else f"error={fp.error}"
        data = fp.data or {}
        keys = [
            "followers",
            "following",
            "company_name",
            "website_domain",
            "verified",
            "likes",
        ]
        summary = " ".join(
            f"{k}={data.get(k)}" for k in keys if k in data and data.get(k) is not None
        )
        return f"[social:{fp.platform}] id={fp.identifier} {status} {summary}".strip()
