from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass(slots=True)
class SRIScraperConfig:
    """Configuración básica para el scraper de SRI.

    Mantiene mismo estilo que ``SuperciasScraperConfig`` para consistencia.
    """

    headless: bool = True
    save_dir: Optional[Path] = Path("data/sri_results")
    navigation_timeout_ms: int = 20_000
    query_timeout_ms: int = 15_000
    dynamic_content_timeout_ms: int = 12_000  # tiempo para que Angular monte inputs
    debug_capture_failures: bool = (
        True  # guardar screenshot/html cuando no se encuentran selectores clave
    )
    cache_ttl_seconds: int = 12 * 60 * 60  # 12h (respuesta SRI cambia menos)
    embed_fetched_at: bool = True
