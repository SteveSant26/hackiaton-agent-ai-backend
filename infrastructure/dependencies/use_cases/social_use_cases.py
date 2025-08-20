from __future__ import annotations

from typing import Dict

from application.use_cases.social.scrape_all_networks import ScrapeAllNetworks
from application.use_cases.social.scrape_single_network import ScrapeSingleNetwork
from domain.interfaces.social_scraper_port import SocialScraperPort

from ..services.social_scrapers import get_social_scrapers


def get_scrape_single_network(platform: str) -> ScrapeSingleNetwork:
    scrapers = get_social_scrapers()
    scraper = scrapers.get(platform)
    if not scraper:
        raise ValueError(f"Plataforma no soportada: {platform}")
    return ScrapeSingleNetwork(scraper)


def get_scrape_all_networks() -> ScrapeAllNetworks:
    scrapers: Dict[str, SocialScraperPort] = get_social_scrapers()
    return ScrapeAllNetworks(scrapers)


__all__ = ["get_scrape_single_network", "get_scrape_all_networks"]
