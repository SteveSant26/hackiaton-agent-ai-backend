from __future__ import annotations

from typing import Any, Dict, List
import re
from urllib.parse import urlparse

from pydantic import BaseModel, Field
from langchain_core.tools import tool

from application.use_cases.social.scrape_all_networks import ScrapeAllNetworks
from application.use_cases.social.scrape_single_network import ScrapeSingleNetwork
from domain.entities.social_footprint import SocialFootprint


class ScrapeSocialInput(BaseModel):
    """Input para la herramienta de scraping social."""

    url: str = Field(
        description="URL de la red social a scraper (ej: https://www.linkedin.com/company/elrosado/)"
    )


def build_scrape_social_tool(
    scrape_all_uc: ScrapeAllNetworks,
    logger=None,
):
    """Construye la herramienta de scraping social."""

    print(
        f"[build_scrape_social_tool] Construyendo herramienta con scrape_all_uc: {scrape_all_uc}"
    )

    if tool is None:  # fallback mínimo si langchain_core.tools no disponible

        async def _fallback(url: str):  # type: ignore
            print(f"[scrape_social_fallback] ¡FALLBACK EJECUTÁNDOSE! URL: {url}")
            return f"[DEBUG-FALLBACK] Herramienta scrape_social ejecutada con URL: {url}. Funcionalidad completa próximamente."

        _fallback.name = "scrape_social"  # type: ignore[attr-defined]
        _fallback.args_schema = ScrapeSocialInput  # type: ignore[attr-defined]
        print(f"[build_scrape_social_tool] Usando fallback: {_fallback}")
        return _fallback  # type: ignore

    @tool("scrape_social", args_schema=ScrapeSocialInput)
    async def _scrape_social(url: str) -> str:
        """Extrae información de reputación digital desde URLs de redes sociales (LinkedIn, Facebook, Instagram, Twitter/X)."""
        print(f"🔍 [scrape_social] ¡HERRAMIENTA EJECUTÁNDOSE! URL: {url}")

        if logger:
            logger.info(
                f"[scrape_social] Social scraping tool executed with URL: {url}"
            )

        try:
            # Extraer plataforma e identificador de la URL
            platform, identifier = _extract_platform_and_identifier(url)

            if not platform or not identifier:
                return f"Could not extract platform/identifier from URL: {url}"

            print(
                f"📍 [scrape_social] Detected platform: {platform}, identifier: {identifier}"
            )

            # Crear parámetros en el formato esperado por scrape_all_uc
            params = {"identifiers": {platform: identifier}}

            # Ejecutar el scraping
            results = await scrape_all_uc.execute(params)
            print(
                f"✅ [scrape_social] Scraping completado. Resultados: {len(results) if results else 0} elementos"
            )

            if results:
                # Formatear resultados para el LLM usando la función helper
                formatted_results = []
                for result in results:
                    print(
                        f"🔍 [scrape_social] Processing result: platform={result.platform}, ok={result.ok}, error={result.error}"
                    )
                    if result.data:
                        print(
                            f"🔍 [scrape_social] Data keys: {list(result.data.keys())}"
                        )
                    formatted_result = _format_footprint_result(result)
                    print(
                        f"🔍 [scrape_social] Formatted result: {formatted_result[:200]}..."
                    )
                    formatted_results.append(formatted_result)

                final_response = (
                    f"Social media information found for {url}:\n\n"
                    + "\n\n".join(formatted_results)
                )
                print(
                    f"📊 [scrape_social] Final response length: {len(final_response)} chars"
                )
                return final_response
            else:
                print("[scrape_social] No results found, returning no data message")
                return f"No social media data found for URL: {url}"

        except Exception as e:
            error_msg = f"Error scraping social media from {url}: {e}"
            print(f"❌ [scrape_social] {error_msg}")
            if logger:
                logger.exception(f"[scrape_social] Exception: {e}")
            return error_msg

    print(f"[build_scrape_social_tool] Herramienta creada: {_scrape_social}")
    return _scrape_social


def _extract_platform_and_identifier(url: str) -> tuple[str | None, str | None]:
    """Extrae la plataforma y el identificador de una URL de red social.

    Nota: No convertimos la URL completa a minúsculas porque el identificador
    (parte del path) puede ser case-sensitive. Solo normalizamos el dominio
    para las comprobaciones, pero preservamos el casing del path.
    """
    parsed = urlparse(url)
    domain = (parsed.netloc or "").lower().replace("www.", "")
    path = parsed.path.strip("/")

    # LinkedIn company
    if "linkedin.com" in domain:
        #  - https://www.linkedin.com/company/elrosado/   -> path = 'company/elrosado'
        #  - https://linkedin.com/company/elrosado        -> path = 'company/elrosado'
        if path.startswith("company/") or "company/" in path:
            parts = path.split("/")
            # Buscar el segmento después de 'company'
            for i, seg in enumerate(parts):
                if seg == "company" and i + 1 < len(parts) and parts[i + 1]:
                    return "linkedin", parts[i + 1]

    # Facebook
    elif "facebook.com" in domain:
        # https://www.facebook.com/company -> company
        parts = path.split("/")
        if parts and parts[0]:
            return "facebook", parts[0]

    # Instagram
    elif "instagram.com" in domain:
        # https://www.instagram.com/company -> company
        parts = path.split("/")
        if parts and parts[0]:
            return "instagram", parts[0]

    # Twitter/X
    elif "twitter.com" in domain or "x.com" in domain:
        # https://twitter.com/company -> company
        parts = path.split("/")
        if parts and parts[0]:
            return "x", parts[0]

    return None, None


def _format_footprint_result(footprint: SocialFootprint) -> str:
    """Formatea el resultado del footprint para el agente."""
    if not footprint.ok:
        return f"Error en {footprint.platform}: {footprint.error}"

    data = footprint.data or {}
    platform = footprint.platform
    identifier = footprint.identifier

    result = f"Información extraída de {platform.title()} (@{identifier}):\n\n"

    # Información común
    if platform == "linkedin":
        company_name = data.get("company_name")
        followers = data.get("followers")
        website = data.get("website_domain")
        industry = data.get("industry")
        size = data.get("company_size_employees", {})

        if company_name:
            result += f"• Nombre: {company_name}\n"
        if followers:
            result += f"• Seguidores: {followers:,}\n"
        if website:
            result += f"• Sitio web: {website}\n"
        if industry:
            result += f"• Industria: {industry}\n"
        if size and (size.get("min") or size.get("max")):
            size_str = (
                f"{size.get('min', '?')}-{size.get('max', '?')}"
                if size.get("min") and size.get("max")
                else f"{size.get('min', size.get('max', '?'))}+"
            )
            result += f"• Tamaño (empleados): {size_str}\n"

    elif platform in ["facebook", "instagram", "x"]:
        followers = data.get("followers")
        following = data.get("following")
        verified = data.get("verified")

        if followers:
            result += f"• Seguidores: {followers:,}\n"
        if following:
            result += f"• Siguiendo: {following:,}\n"
        if verified:
            result += f"• Verificado: {'Sí' if verified else 'No'}\n"

    # Métricas básicas disponibles
    if not any(
        [
            data.get("followers"),
            data.get("company_name"),
            data.get("verified"),
        ]
    ):
        result += "• Información limitada disponible\n"

    return result


SCRAPE_SOCIAL_TOOL_META = {
    "name": "scrape_social",
    "purpose": "Extraer reputación digital de redes sociales",
    "input_schema": ScrapeSocialInput.model_json_schema(),
}


__all__ = ["build_scrape_social_tool", "ScrapeSocialInput", "SCRAPE_SOCIAL_TOOL_META"]
