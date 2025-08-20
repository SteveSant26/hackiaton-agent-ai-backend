from __future__ import annotations

import os
from typing import Dict


from infrastructure.core.settings_config import settings
from domain.interfaces.social_scraper_port import SocialScraperPort
from infrastructure.scrappers.social_networks import (
    SocialScraperConfig,
    FacebookClient,
    InstagramClient,
    LinkedInCompanyClient,
    TikTokClient,
    XClient,
)


def get_social_scrapers() -> Dict[str, SocialScraperPort]:
    api_key = settings.scrapper_settings.scrapingdog_api_key
    cfg = SocialScraperConfig(api_key=api_key)
    return {
        "facebook": FacebookClient(cfg),
        "instagram": InstagramClient(cfg),
        "linkedin": LinkedInCompanyClient(cfg),
        "tiktok": TikTokClient(cfg),
        "x": XClient(cfg),
    }


__all__ = ["get_social_scrapers"]
