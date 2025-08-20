from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

import httpx

from application.mixins.logging_mixin import LoggingMixin
from domain.entities.social_footprint import SocialFootprint
from domain.exceptions.social import (
    SocialAuthError,
    SocialNotFoundError,
    SocialTimeoutError,
    SocialUpstreamError,
)
from domain.interfaces.social_scraper_port import SocialScraperPort

from .config import SocialScraperConfig


class _CacheMixin:
    def _cache_path(self, key: str) -> Optional[Path]:
        cfg = getattr(self, "config", None)
        save_dir = getattr(cfg, "save_dir", None)
        if not save_dir:
            return None
        platform = getattr(self, "platform", "social")
        return save_dir / f"{platform}_{key}.json"

    def _load_cached(self, key: str) -> Optional[Dict[str, Any]]:
        path = self._cache_path(key)
        if not path or not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None
        # opcional: TTL check se omite por simplicidad
        return data

    def _save_cache(self, key: str, data: Dict[str, Any]) -> None:
        path = self._cache_path(key)
        if not path:
            return
        try:
            if data.get("error"):
                return
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        except Exception:
            pass


class ScrapingDogHTTPClient(SocialScraperPort, LoggingMixin, _CacheMixin):
    """Cliente base para endpoints de ScrapingDog por plataforma.

    Implementaciones concretas solo deben definir `platform`, `endpoint_path`
    y `_map_to_footprint()`.
    """

    BASE_URL = "https://api.scrapingdog.com/"
    platform: str = ""
    endpoint_path: str = ""

    def __init__(self, config: Optional[SocialScraperConfig] = None, **overrides):
        super().__init__()
        self.config = config or SocialScraperConfig()
        for k, v in overrides.items():
            if hasattr(self.config, k):
                if k == "save_dir" and v is not None:
                    v = Path(v)
                setattr(self.config, k, v)
        if self.config.save_dir:
            self.config.save_dir.mkdir(parents=True, exist_ok=True)
        self.timeout = (self.config.request_timeout_ms or 20_000) / 1000.0

    async def fetch(self, identifier: str) -> SocialFootprint:  # type: ignore[override]
        ident = (identifier or "").strip()
        if not ident:
            raise ValueError("identifier requerido")
        cached = self._load_cached(ident)
        if cached:
            cached["_cache_hit"] = True
            return SocialFootprint(**cached)
        
        api_key = self._require_api_key()
        
        # Modo de prueba cuando no hay API key real
        if api_key == "test_api_key":
            self.logger.info(f"[{self.platform}] Simulando scraping para {ident} (modo test)")
            return SocialFootprint(
                platform=self.platform,
                identifier=ident,
                ok=False,
                error="API key no configurada - modo de prueba",
                data={}
            )
        
        params = {"api_key": api_key, **self._build_params(ident)}
        url = self.BASE_URL + self.endpoint_path
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.get(url, params=params)
        except httpx.ReadTimeout:
            raise SocialTimeoutError()
        except Exception as e:  # pragma: no cover
            raise SocialUpstreamError(str(e))
        if resp.status_code == 401:
            raise SocialAuthError()
        if resp.status_code == 404:
            raise SocialNotFoundError()
        if resp.status_code >= 400:
            raise SocialUpstreamError(f"http_{resp.status_code}")
        try:
            data = resp.json()
        except Exception:
            raise SocialUpstreamError("invalid_json")
        footprint = self._map_to_footprint(ident, data)
        self._save_cache(ident, footprint.model_dump())
        return footprint

    def _require_api_key(self) -> str:
        api_key = self.config.api_key or ""
        if not api_key:
            # Para pruebas: retornar API key de prueba en lugar de lanzar excepción
            self.logger.warning("No API key configured, using test mode")
            return "test_api_key"
        return api_key

    def _build_params(self, identifier: str) -> Dict[str, Any]:
        # Por defecto, ScrapingDog usa `username` para redes; se puede sobrescribir
        return {"username": identifier}

    def _map_to_footprint(
        self, identifier: str, payload: Dict[str, Any]
    ) -> SocialFootprint:
        raise NotImplementedError


__all__ = ["ScrapingDogHTTPClient", "SocialScraperConfig"]
