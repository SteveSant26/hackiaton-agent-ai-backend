from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional, TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover
    from .supercias_playwright_scraper import SuperciasPlaywrightScraper


def cache_path(scraper: "SuperciasPlaywrightScraper", ruc: str) -> Optional[Path]:
    if not scraper.config.save_dir:
        return None
    return scraper.config.save_dir / f"{ruc}.json"


def load_cached_if_fresh(
    scraper: "SuperciasPlaywrightScraper", ruc: str
) -> Optional[Dict[str, Any]]:
    path = cache_path(scraper, ruc)
    if not path or not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    if data.get("error"):
        scraper.logger.debug("[supercias_pw:cache] MISS (tiene error) ruc=%s", ruc)
        return None
    return data


def save_cache(
    scraper: "SuperciasPlaywrightScraper", ruc: str, data: Dict[str, Any]
) -> None:
    try:
        # No guardar si hubo error
        if data.get("error"):
            scraper.logger.debug(
                "[supercias_pw:cache] SKIP save (tiene error) ruc=%s error=%s",
                ruc,
                data.get("error"),
            )
            return
        path = cache_path(scraper, ruc)
        if not path:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        if scraper.config.embed_fetched_at:
            data["_fetched_at"] = datetime.now(timezone.utc).isoformat()
        path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        scraper.logger.debug(
            "[supercias_pw:cache] Guardado JSON ruc=%s path=%s", ruc, path
        )
    except Exception as e:  # pragma: no cover
        scraper.logger.debug(f"No se pudo guardar JSON para {ruc}: {e}")


__all__ = ["cache_path", "load_cached_if_fresh", "save_cache"]
