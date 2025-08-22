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
from infrastructure.logging.decorators import log_execution, log_performance

from .config import SocialScraperConfig


class _CacheMixin(LoggingMixin):
    """Mixin de caché para scrapers sociales.

    Mejoras:
      - TTL configurable (usa config.cache_ttl_seconds si existe)
      - Capa de caché en memoria (evita I/O repetido en la misma sesión)
      - Logs más claros: evita confundir "Iniciando fetch" cuando realmente se devuelve caché
    """

    # Caché en memoria: { platform: { key: (timestamp_epoch, data_dict) } }
    _memory_cache: Dict[str, Dict[str, tuple[float, Dict[str, Any]]]] = {}

    def _ttl_seconds(self) -> int:
        cfg = getattr(self, "config", None)
        if cfg and getattr(cfg, "cache_ttl_seconds", None):  # type: ignore[attr-defined]
            return int(getattr(cfg, "cache_ttl_seconds"))  # type: ignore[attr-defined]
        # Fallback previo (24h)
        return 24 * 60 * 60

    # --------- In-memory layer ---------
    def _load_memory_if_fresh(self, key: str) -> Optional[Dict[str, Any]]:
        import time

        plat_cache = self._memory_cache.setdefault(self.platform, {})
        item = plat_cache.get(key)
        if not item:
            return None
        ts, data = item
        if (time.time() - ts) <= self._ttl_seconds():
            return data
        # expirado en memoria -> eliminar
        plat_cache.pop(key, None)
        return None

    def _save_memory(self, key: str, data: Dict[str, Any]) -> None:
        import time

        plat_cache = self._memory_cache.setdefault(self.platform, {})
        plat_cache[key] = (time.time(), data)

    # --------- File layer (persistente) ---------
    def _load_cached_if_fresh(self, key: str) -> Optional[Dict[str, Any]]:
        import datetime

        # 1) Memoria
        mem = self._load_memory_if_fresh(key)
        if mem is not None:
            self.logger.debug(f"[{self.platform}] Memory cache HIT para {key}")
            return mem
        # 2) Disco
        path = self._cache_path(key)
        if not path or not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as e:
            self.logger.warning(f"[{self.platform}] Error cargando cache {path}: {e}")
            return None
        if data.get("error"):
            self.logger.debug(f"[{self.platform}] Cache MISS (tiene error) para {key}")
            return None
        ttl = self._ttl_seconds()
        fetched_at = data.get("fetched_at") or data.get("_fetched_at")
        if fetched_at:
            try:
                fetched_dt = datetime.datetime.fromisoformat(
                    fetched_at.replace("Z", "+00:00")
                )
                now = datetime.datetime.now(datetime.timezone.utc)
                age = (now - fetched_dt).total_seconds()
                if age <= ttl:
                    self._save_memory(key, data)  # warm memory
                    return data
                self.logger.info(
                    f"[{self.platform}] Cache expirado para {key} (age={age:.1f}s ttl={ttl}s)"
                )
                return None
            except Exception as e:
                self.logger.warning(
                    f"[{self.platform}] Error parseando fetched_at en cache {path}: {e}"
                )
                return None
        # Fallback a mtime
        try:
            mtime = path.stat().st_mtime
            now_ts = datetime.datetime.now().timestamp()
            age = now_ts - mtime
            if age <= ttl:
                self._save_memory(key, data)
                return data
            self.logger.info(
                f"[{self.platform}] Cache expirado por mtime para {key} (age={age:.1f}s ttl={ttl}s)"
            )
            return None
        except Exception as e:
            self.logger.warning(
                f"[{self.platform}] Error obteniendo mtime de cache {path}: {e}"
            )
            return None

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

    @log_execution(log_level="INFO", include_result=False)
    @log_performance(threshold_seconds=5.0)
    async def fetch(self, identifier: str) -> SocialFootprint:  # type: ignore[override]
        ident = (identifier or "").strip()
        if not ident:
            self.logger.error(f"[{self.platform}] Identificador requerido vacío")
            raise ValueError("identifier requerido")

        # Primero: intentar caché (memoria / disco)
        cached = self._load_cached_if_fresh(ident)
        if cached:
            cached["_cache_hit"] = True
            self.logger.info(
                f"[{self.platform}] Cache HIT (no se hace request) para {ident}"
            )
            return SocialFootprint(**cached)

        self.logger.info(
            f"[{self.platform}] Cache MISS para {ident}, iniciando request upstream"
        )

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
                self.logger.debug(f"[{self.platform}] Response headers: {resp.headers}")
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
            self.logger.debug(f"[{self.platform}] JSON recibido: {data}")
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
        # También almacenar en memoria inmediatamente
        try:
            self._save_memory(ident, footprint.model_dump())
        except Exception:
            pass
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
