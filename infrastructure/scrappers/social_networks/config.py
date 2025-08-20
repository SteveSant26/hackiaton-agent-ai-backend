from __future__ import annotations

from dataclasses import dataclass
from typing import Optional
from pathlib import Path


@dataclass(slots=True)
class SocialScraperConfig:
    """Config común para scrapers sociales (consistente con SRI/Supercias)."""

    api_key: Optional[str] = None
    headless: bool = True
    save_dir: Optional[Path] = Path("data/social_results")
    request_timeout_ms: int = 20_000
    cache_ttl_seconds: int = 6 * 60 * 60
    embed_fetched_at: bool = True


__all__ = ["SocialScraperConfig"]
