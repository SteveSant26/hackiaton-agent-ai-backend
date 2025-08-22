from __future__ import annotations

from typing import Dict

from application.use_cases.social.scrape_all_networks import ScrapeAllNetworks
from application.use_cases.social.scrape_single_network import ScrapeSingleNetwork
from domain.interfaces.social_scraper_port import SocialScraperPort

from ..services.social_scrapers import get_social_scrapers
from infrastructure.scrappers.social_networks import (
    SocialScraperConfig,
    FacebookClient,
    InstagramClient,
    LinkedInCompanyClient,
    XClient,
)
from infrastructure.core.settings_config import settings


def get_scrape_single_network(platform: str) -> ScrapeSingleNetwork:
    """Crea solo el scraper necesario para la plataforma indicada (lazy-init)."""
    api_key = settings.scrapper_settings.scrapingdog_api_key
    cfg = SocialScraperConfig(api_key=api_key)
    platform_l = (platform or "").lower()
    if platform_l == "facebook":
        scraper = FacebookClient(cfg)
    elif platform_l == "instagram":
        scraper = InstagramClient(cfg)
    elif platform_l == "linkedin":
        scraper = LinkedInCompanyClient(cfg)
    elif platform_l in {"x", "twitter"}:
        scraper = XClient(cfg)
    else:
        raise ValueError(f"Plataforma no soportada: {platform}")
    return ScrapeSingleNetwork(scraper)


def get_scrape_all_networks() -> ScrapeAllNetworks:
    scrapers: Dict[str, SocialScraperPort] = get_social_scrapers()
    return ScrapeAllNetworks(scrapers)


__all__ = ["get_scrape_single_network", "get_scrape_all_networks"]
