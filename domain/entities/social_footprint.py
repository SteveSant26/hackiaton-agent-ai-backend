from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from pydantic import BaseModel, Field


class SocialFootprint(BaseModel):
    """Salida normalizada para scrapers de redes sociales.

    Mantiene el estilo de entidades existentes (pydantic BaseModel) y campos
    explícitos con defaults. Similar a respuestas de SRI/Supercias, incluye
    `fetched_at` ISO y `error` opcional.
    """

    platform: str = Field(..., description="facebook | instagram | linkedin | tiktok | x")
    identifier: str = Field(..., description="username | id | url consultada")
    ok: bool = Field(default=False, description="True si la obtención fue exitosa")
    error: Optional[str] = Field(default=None, description="not_found | auth | timeout | upstream | other")
    data: dict[str, Any] = Field(default_factory=dict, description="payload específico del scraper")
    fetched_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(),
        description="Timestamp ISO-8601 UTC",
    )


__all__ = ["SocialFootprint"]
