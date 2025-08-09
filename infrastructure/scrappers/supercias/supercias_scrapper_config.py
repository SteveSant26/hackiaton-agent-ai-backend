from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass(slots=True)
class SuperciasScraperConfig:
    headless: bool = True
    save_dir: Optional[Path] = Path("data/supercias_results")
    navigation_timeout_ms: int = 20_000
    captcha_visible_timeout_ms: int = 10_000
    autocomplete_timeout_ms: int = 8_000
    ocr_whitelist: str = "0123456789"
    captcha_image_filename: str = "captcha.png"
    
    cache_ttl_seconds: int = 24 * 60 * 60   # 24h
    embed_fetched_at: bool = True    