from __future__ import annotations

from pathlib import Path
from typing import List

from application.use_cases.base_use_case import BaseUseCase
from domain.entities.social_footprint import SocialFootprint


class UpdateReadmeWithResults(BaseUseCase[List[SocialFootprint], bool]):
    """Caso de uso: actualizar docs/readme con resultados de scraping.

    Mantiene el estilo simple de otros casos de uso: poca lógica de infra.
    """

    def __init__(self, readme_path: Path | None = None):
        super().__init__()
        self.readme_path = readme_path or Path("scrapingdog/readme.md")

    async def execute(self, results: List[SocialFootprint]) -> bool:
        lines = [
            "# Social scraping results\n\n",
            "Plataforma | Identificador | OK | Error\n",
            "---|---|---|---\n",
        ]
        for r in results:
            lines.append(
                f"{r.platform} | {r.identifier} | {str(r.ok).lower()} | {r.error or ''}\n"
            )
        try:
            self.readme_path.write_text("".join(lines), encoding="utf-8")
            return True
        except Exception:
            return False


__all__ = ["UpdateReadmeWithResults"]
