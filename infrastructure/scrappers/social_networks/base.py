from __future__ import annotations

import json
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


class _CacheMixin(LoggingMixin):
    def __init__(self):
        super().__init__()
        self.platform = getattr(self, "platform", "social")

    def _cache_path(self, key: str) -> Optional[Path]:
        cfg = getattr(self, "config", None)
        save_dir = getattr(cfg, "save_dir", None)
        if not save_dir:
            return None
        return save_dir / f"{self.platform}_{key}.json"

    def _load_cached(self, key: str) -> Optional[Dict[str, Any]]:
        path = self._cache_path(key)
        if not path or not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as e:
            self.logger.warning(f"[{self.platform}] Error cargando cache {path}: {e}")
            return None
        return data

    def _save_cache(self, key: str, data: Dict[str, Any]) -> None:
        path = self._cache_path(key)
        if not path:
            return
        try:
            if data.get("error"):
                self.logger.debug(
                    f"[{self.platform}] Cache omitida para {key} (tiene error)"
                )
                return
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            self.logger.info(f"[{self.platform}] Cache guardada en {path}")
        except Exception as e:
            self.logger.warning(f"[{self.platform}] Error guardando cache {path}: {e}")


class ScrapingDogHTTPClient(SocialScraperPort, _CacheMixin):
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
        self.logger.info(
            f"[{self.platform}] Inicializado scraper con timeout={self.timeout}s"
        )

    async def fetch(self, identifier: str) -> SocialFootprint:  # type: ignore[override]
        ident = (identifier or "").strip()
        if not ident:
            self.logger.error(f"[{self.platform}] Identificador requerido vacío")
            raise ValueError("identifier requerido")

        self.logger.info(f"[{self.platform}] Iniciando fetch para {ident}")

        cached = self._load_cached(ident)
        if cached:
            cached["_cache_hit"] = True
            self.logger.info(f"[{self.platform}] Cache HIT para {ident}")
            return SocialFootprint(**cached)

        api_key = self._require_api_key()

        if api_key == "test_api_key":
            self.logger.info(
                f"[{self.platform}] Simulando scraping para {ident} (modo test)"
            )
            return SocialFootprint(
                platform=self.platform,
                identifier=ident,
                ok=False,
                error="API key no configurada - modo de prueba",
                data={},
            )

        params = {"api_key": api_key, **self._build_params(ident)}
        url = self.BASE_URL + self.endpoint_path
        self.logger.debug(
            f"[{self.platform}] Request GET {url} con params={list(params.keys())}"
        )

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.get(url, params=params)
                print()
                print()
                print(resp)
                print()
                print()
                print()
                print()
        except httpx.ReadTimeout:
            self.logger.error(
                f"[{self.platform}] Timeout en request {url} para {ident}"
            )
            raise SocialTimeoutError()
        except Exception as e:
            self.logger.error(
                f"[{self.platform}] Error inesperado en request {url}: {e}"
            )
            raise SocialUpstreamError(str(e))

        self.logger.info(f"[{self.platform}] Respuesta {resp.status_code} para {ident}")

        if resp.status_code == 401:
            raise SocialAuthError()
        if resp.status_code == 404:
            raise SocialNotFoundError()
        if resp.status_code >= 400:
            raise SocialUpstreamError(f"http_{resp.status_code}")

        try:
            data = resp.json()
            print()
            print()
            print()
            print()
            print()
            print()
            print(f"[{self.platform}] JSON recibido: {data}")
            print()
            print()
            print()
            print()
            print()
            print()
        except Exception as e:
            self.logger.error(
                f"[{self.platform}] JSON inválido en respuesta de {ident}: {e}"
            )
            raise SocialUpstreamError("invalid_json")

        footprint = self._map_to_footprint(ident, data)
        self.logger.info(
            f"[{self.platform}] Footprint mapeado para {ident}, ok={footprint.ok}"
        )
        self._save_cache(ident, footprint.model_dump())
        self.logger.info(f"[{self.platform}] Fetch terminado para {ident}")
        return footprint

    def _require_api_key(self) -> str:
        api_key = self.config.api_key or ""
        if not api_key:
            self.logger.warning(
                f"[{self.platform}] API key no configurada, usando test mode"
            )
            return "test_api_key"
        return api_key

    def _build_params(self, identifier: str) -> Dict[str, Any]:
        self.logger.debug(f"[{self.platform}] Construyendo params para {identifier}")
        return {"username": identifier}

    def _map_to_footprint(
        self, identifier: str, payload: Dict[str, Any]
    ) -> SocialFootprint:
        raise NotImplementedError
