from __future__ import annotations

from typing import Any, Dict, List
from urllib.parse import urlparse


from pydantic import BaseModel, Field
from langchain_core.tools import tool

from application.use_cases.social.scrape_all_networks import ScrapeAllNetworks
from domain.entities.social_footprint import SocialFootprint
from infrastructure.logging.decorators import log_execution, log_performance


class ScrapeSocialInput(BaseModel):
    """Input para la herramienta de scraping social."""

    url: str = Field(
        description="URL de la red social a scraper (ej: https://www.linkedin.com/company/elrosado/)"
    )


@log_execution(include_args=False, include_result=True, log_level="INFO")
@log_performance(threshold_seconds=1.0)
def build_scrape_social_tool(
    scrape_all_uc: ScrapeAllNetworks | None,
    logger=None,
    *,
    scrape_single_factory=None,
):
    """Construye la herramienta de scraping social."""

    if logger:
        logger.debug(
            "[build_scrape_social_tool] Construyendo herramienta con scrape_all_uc: %s",
            scrape_all_uc,
        )

    @tool("scrape_social", args_schema=ScrapeSocialInput)
    async def _scrape_social(url: str) -> str:
        """Extrae información de reputación digital desde URLs de redes sociales (LinkedIn, Facebook, Instagram, Twitter/X)."""
        p = urlparse(url)
        if not p.scheme or not p.netloc or not p.path or p.path.strip("/") == "":
            return f"Invalid social URL (needs full path): {url}"
        if logger:
            logger.info("🔍 [scrape_social] Ejecutando herramienta con URL: %s", url)

        try:
            # Extraer plataforma e identificador de la URL
            platform, identifier = _extract_platform_and_identifier(url)

            if not platform or not identifier:
                return f"Could not extract platform/identifier from URL: {url}"

            if logger:
                logger.debug(
                    "📍 [scrape_social] Detected platform: %s, identifier: %s",
                    platform,
                    identifier,
                )

            # Ejecutar scraping: usa single_factory si existe para lazy-init
            results: List[SocialFootprint] = []
            if scrape_single_factory is not None:
                try:
                    uc = scrape_single_factory(platform)
                    results = [await uc.execute({"identifier": identifier})]
                except Exception as e:
                    if logger:
                        logger.error("[scrape_social] single_factory failed: %s", e)
                    results = []
            elif scrape_all_uc is not None:
                params = {"identifiers": {platform: identifier}}
                results = await scrape_all_uc.execute(params)
            else:
                return "No social scraping provider available"
            if logger:
                logger.info(
                    "✅ [scrape_social] Scraping completado. Resultados: %s elementos",
                    len(results) if results else 0,
                )

            if results:
                formatted_results = []
                for result in results:
                    if logger:
                        logger.debug(
                            "🔍 [scrape_social] Processing result: platform=%s, ok=%s, error=%s",
                            result.platform,
                            result.ok,
                            result.error,
                        )
                        if result.data:
                            logger.debug(
                                "🔍 [scrape_social] Data keys: %s",
                                list(result.data.keys()),
                            )
                    formatted_result = _format_footprint_result(result)
                    if logger:
                        logger.debug(
                            "🔍 [scrape_social] Formatted result (preview): %s",
                            formatted_result[:200],
                        )
                    formatted_results.append(formatted_result)

                final_response = (
                    f"Social media information found for {url}:\n\n"
                    + "\n\n".join(formatted_results)
                )
                if logger:
                    logger.info(
                        "📊 [scrape_social] Final response length: %s chars",
                        len(final_response),
                    )
                return final_response
            else:
                if logger:
                    logger.warning(
                        "[scrape_social] No results found, returning no data message"
                    )
                return f"No social media data found for URL: {url}"

        except Exception as e:
            error_msg = f"Error scraping social media from {url}: {e}"
            if logger:
                logger.error("❌ [scrape_social] %s", error_msg)
            return error_msg

    if logger:
        logger.debug(
            "[build_scrape_social_tool] Herramienta creada: %s", _scrape_social
        )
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
        if path.startswith("company/") or "company/" in path:
            parts = path.split("/")
            for i, seg in enumerate(parts):
                if seg == "company" and i + 1 < len(parts) and parts[i + 1]:
                    return "linkedin", parts[i + 1]

    # Facebook
    elif "facebook.com" in domain:
        parts = path.split("/")
        if parts and parts[0]:
            return "facebook", parts[0]

    # Instagram
    elif "instagram.com" in domain:
        parts = path.split("/")
        if parts and parts[0]:
            return "instagram", parts[0]

    # Twitter/X
    elif "twitter.com" in domain or "x.com" in domain:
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

    header = f"Información extraída de {platform.title()} (@{identifier}):\n\n"
    body = ""

    if platform == "linkedin":
        body = _format_linkedin(data)
    elif platform == "instagram":
        body = _format_instagram(data)
    elif platform in ["facebook", "x"]:
        body = _format_facebook_or_x(data)

    if not body.strip():
        body = "• Información limitada disponible\n"

    return header + body


def _format_linkedin(data: Dict[str, Any]) -> str:
    result = ""
    company_name = data.get("company_name")
    followers = data.get("followers")
    website = data.get("website_domain")
    industry = data.get("industry")
    size = data.get("company_size_employees", {})

    if company_name:
        result += f"• Nombre: {company_name}\n"
    if followers:
        try:
            result += f"• Seguidores: {int(followers):,}\n"
        except Exception:
            result += f"• Seguidores: {followers}\n"
    if website:
        result += f"• Sitio web: {website}\n"
    if industry:
        result += f"• Industria: {industry}\n"
    if isinstance(size, dict) and (size.get("min") or size.get("max")):
        size_str = (
            f"{size.get('min', '?')}-{size.get('max', '?')}"
            if size.get("min") and size.get("max")
            else f"{size.get('min', size.get('max', '?'))}+"
        )
        result += f"• Tamaño (empleados): {size_str}\n"
    return result


def _format_instagram(data: Dict[str, Any]) -> str:
    result = ""
    full_name = data.get("full_name")
    category_name = data.get("category_name")
    bio = data.get("bio") or ""
    bio_domains = data.get("bio_link_domains") or []
    followers = data.get("followers")
    following = data.get("following")
    ratio = data.get("followers_following_ratio")
    verified = bool(data.get("verified"))
    is_private = bool(data.get("is_private"))
    highlight_reel_count = data.get("highlight_reel_count")
    videos_count = data.get("videos_count")
    last_activity_ts = data.get("last_activity_ts")
    avg_video_views = data.get("avg_video_views")

    # Identidad
    if full_name:
        result += f"• Nombre: {full_name}\n"
    if category_name:
        result += f"• Categoría: {category_name}\n"
    if bio:
        bio_short = bio.strip()
        if len(bio_short) > 180:
            bio_short = bio_short[:177].rstrip() + "…"
        result += f"• Bio: {bio_short}\n"

    # Enlaces en bio (compacto)
    if bio_domains:
        domains_view = ", ".join(bio_domains[:5])
        extra = len(bio_domains) - 5
        if extra > 0:
            domains_view += f" (+{extra})"
        result += f"• Dominios en bio: {domains_view}\n"

    # Métricas de audiencia y cuenta
    if followers is not None:
        try:
            result += f"• Seguidores: {int(followers):,}\n"
        except Exception:
            result += f"• Seguidores: {followers}\n"
    if following is not None:
        try:
            result += f"• Siguiendo: {int(following):,}\n"
        except Exception:
            result += f"• Siguiendo: {following}\n"
    if ratio is not None:
        try:
            result += f"• Ratio seguidores/siguiendo: {float(ratio):.2f}\n"
        except Exception:
            result += f"• Ratio seguidores/siguiendo: {ratio}\n"
    result += f"• Verificado: {'Sí' if verified else 'No'}\n"
    if is_private:
        result += "• Cuenta privada\n"

    # Actividad y contenido
    if isinstance(highlight_reel_count, (int, float)):
        result += f"• Historias destacadas: {int(highlight_reel_count)}\n"
    if isinstance(videos_count, (int, float)):
        result += f"• Videos analizados: {int(videos_count)}\n"
    if last_activity_ts:
        try:
            from datetime import datetime, timezone

            dt = datetime.fromtimestamp(int(last_activity_ts), tz=timezone.utc)
            result += f"• Última actividad (videos): {dt.date().isoformat()}\n"
        except Exception:
            result += f"• Última actividad (videos): {last_activity_ts}\n"
    if avg_video_views is not None:
        try:
            result += f"• Promedio vistas de video: {int(round(float(avg_video_views))):,}\n"
        except Exception:
            result += f"• Promedio vistas de video: {avg_video_views}\n"

    return result


def _format_facebook_or_x(data: Dict[str, Any]) -> str:
    result = ""
    followers = data.get("followers")
    following = data.get("following")
    verified = data.get("verified")

    if followers:
        try:
            result += f"• Seguidores: {int(followers):,}\n"
        except Exception:
            result += f"• Seguidores: {followers}\n"
    if following:
        try:
            result += f"• Siguiendo: {int(following):,}\n"
        except Exception:
            result += f"• Siguiendo: {following}\n"
    if verified is not None:
        result += f"• Verificado: {'Sí' if verified else 'No'}\n"
    return result


SCRAPE_SOCIAL_TOOL_META = {
    "name": "scrape_social",
    "purpose": "Extraer reputación digital de redes sociales",
    "input_schema": ScrapeSocialInput.model_json_schema(),
}


__all__ = ["build_scrape_social_tool", "ScrapeSocialInput", "SCRAPE_SOCIAL_TOOL_META"]
