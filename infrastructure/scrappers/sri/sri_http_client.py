from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional, List

import httpx

from infrastructure.logging import log_execution, log_performance

from application.mixins.logging_mixin import LoggingMixin
from domain.interfaces.company_scrapper import ICompanyDataSource
from .sri_scraper_config import SRIScraperConfig


class SRIHTTPClient(ICompanyDataSource, LoggingMixin):  # type: ignore[misc]
    """Cliente HTTP directo para el endpoint público de SRI (sin Playwright).

    Sigue el mismo patrón de configuración que el *SuperciasPlaywrightScraper* usando
    ``SRIScraperConfig`` + overrides dinámicos.
    """

    BASE_URL = (
        "https://srienlinea.sri.gob.ec/sri-catastro-sujeto-servicio-internet/rest/"
    )
    COMPLETE_URL = BASE_URL + "ConsolidadoContribuyente/obtenerPorNumerosRuc"

    def __init__(self, config: Optional[SRIScraperConfig] = None, **overrides):
        super().__init__()
        if config is None:
            config = SRIScraperConfig()
        # Backward compatibility: allow 'timeout' override mapping to query_timeout_ms
        if "timeout" in overrides and "query_timeout_ms" not in overrides:
            try:
                overrides["query_timeout_ms"] = int(
                    float(overrides.pop("timeout")) * 1000
                )
            except Exception:
                overrides.pop("timeout", None)
        for key, value in overrides.items():
            if hasattr(config, key):
                if key == "save_dir" and value is not None:
                    value = Path(value)  # type: ignore
                setattr(config, key, value)
        # Asegurar save_dir
        if config.save_dir:
            config.save_dir.mkdir(parents=True, exist_ok=True)
        self.config = config
        # Derivar timeout HTTP en segundos desde query_timeout_ms
        self.timeout = (
            (self.config.query_timeout_ms / 1000.0)
            if self.config.query_timeout_ms
            else 15.0
        )
        self.logger.debug(
            "[sri-http:init] Config -> query_timeout_ms=%s save_dir=%s ttl=%s embed_fetched_at=%s",
            self.config.query_timeout_ms,
            self.config.save_dir,
            self.config.cache_ttl_seconds,
            self.config.embed_fetched_at,
        )
    @log_execution(log_level="INFO", include_result=False)
    @log_performance(threshold_seconds=3.0)
    async def get_company_info_by_ruc(self, ruc: str, *, force_refresh: bool = False) -> Dict[str, Any]:  # type: ignore[override]
        """Obtiene datos de contribuyente desde endpoint HTTP del SRI.

        Variantes probadas: input original, normalizado (agrega 001 si 10 dígitos), base de 10 dígitos.
        """
        original = (ruc or "").strip()
        norm = self._normalize_ruc(original)
        if not norm:
            return {}
        self.logger.info("[sri-http] consulta ruc=%s original=%s", norm, original)
        # Cache check
        if not force_refresh:
            cached = self._load_cached(norm)
            if cached is not None:
                self.logger.info(
                    "[sri-http] Cache HIT ruc=%s fetched_at=%s age_ok=%s",
                    norm,
                    cached.get("_fetched_at"),
                    True,
                )
                cached["_cache_hit"] = True
                return cached
        else:
            self.logger.debug("[sri-http] force_refresh activo, se ignora caché")
        # Valid lengths para RUC (13). (La cédula de 10 se transforma a 13 con 001)
        if len(norm) not in (13,):
            return {
                "tax_id": norm,
                "error": "invalid_format",
                "detail": f"length={len(norm)}",
            }
        variants = self._build_variants(original, norm)
        success, errors = await self._try_variants(variants, norm, original)
        if success:
            self.logger.info("[sri-http] consulta exitosa ruc=%s", norm)
            self._save_cache(norm, success)
            return success
        return {"tax_id": norm, "error": "all_variants_failed", "errors": errors}

    def _build_variants(self, original: str, norm: str) -> List[str]:
        variants: List[str] = []
        if original and original != norm:
            variants.append(original)
        variants.append(norm)
        if len(norm) == 13 and norm.endswith("001"):
            base10 = norm[:-3]
            if base10 not in variants:
                variants.append(base10)
        return variants

    async def _try_variants(
        self, variants: List[str], norm: str, original: str
    ) -> tuple[Optional[Dict[str, Any]], List[Dict[str, Any]]]:
        errors: List[Dict[str, Any]] = []
        for candidate in variants:
            result = await self._fetch_candidate(candidate)
            if "error" not in result:
                if candidate != norm:
                    result["_queried_ruc_variant"] = candidate
                if original != norm:
                    result["_input_tax_id"] = original
                return result, errors
            errors.append({"variant": candidate, **result})
        return None, errors

    async def _fetch_candidate(self, ruc: str) -> Dict[str, Any]:
        params = {"ruc": ruc}
        url = self.COMPLETE_URL
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.get(url, params=params, headers=self._headers())
        except Exception as e:  # pragma: no cover
            self.logger.warning("[sri-http] network error ruc=%s err=%s", ruc, e)
            return {"tax_id": ruc, "error": "network", "detail": str(e)}

        status = resp.status_code
        text_snippet = resp.text[:160] if resp.text else ""
        if status == 204:
            # SRI devuelve 204 No Content para RUC inexistente / inválido
            return {"tax_id": ruc, "error": "not_found"}
        if status >= 400:
            self.logger.warning(
                "[sri-http] http %s ruc=%s body_snip=%r", status, ruc, text_snippet
            )
            return {"tax_id": ruc, "error": f"http_{status}", "snippet": text_snippet}

        # Intentar JSON
        try:
            data = resp.json()
        except json.JSONDecodeError:
            self.logger.warning(
                "[sri-http] invalid json ruc=%s status=%s body_snip=%r",
                ruc,
                status,
                text_snippet,
            )
            return {"tax_id": ruc, "error": "invalid_json", "snippet": text_snippet}

        if not isinstance(data, list) or not data:
            return {"tax_id": ruc, "error": "not_found"}

        raw = data[0] or {}
        mapped = self._map_fields(ruc, raw)
        mapped["_http_status"] = status
        return mapped

    # ---- helpers ---- #
    def _headers(self) -> Dict[str, str]:
        # Cabeceras mínimas (user-agent simple). Si SRI refuerza verificación, ajustar aquí.
        return {
            "Accept": "application/json, text/plain, */*",
            "User-Agent": "Mozilla/5.0 (compatible; SRIClient/1.0; +https://example.local)",
            "Referer": "https://srienlinea.sri.gob.ec/",
            "Accept-Language": "es-EC,es;q=0.9,en;q=0.8",
            "Origin": "https://srienlinea.sri.gob.ec",
        }

    def _normalize_ruc(self, raw: str) -> str:
        raw = (raw or "").strip()
        digits = "".join(ch for ch in raw if ch.isdigit())
        if len(digits) == 10:
            return digits + "001"
        return digits

    def _map_fields(self, ruc: str, raw: Dict[str, Any]) -> Dict[str, Any]:
        info_fechas = raw.get("informacionFechasContribuyente") or {}
        # Campos que parecen útiles para consolidar (coherentes con supercias naming donde posible)
        result: Dict[str, Any] = {
            "tax_id": ruc,
            "legal_name": raw.get("razonSocial"),
            "status": raw.get("estadoContribuyenteRuc"),
            "main_activity": raw.get("actividadEconomicaPrincipal"),
            "taxpayer_type": raw.get("tipoContribuyente"),
            "regime": raw.get("regimen"),
            "regime_category": raw.get("categoria"),
            "must_keep_accounting": raw.get("obligadoLlevarContabilidad"),
            "withholding_agent": raw.get("agenteRetencion"),
            "special_taxpayer": raw.get("contribuyenteEspecial"),
            "ghost_taxpayer": raw.get("contribuyenteFantasma"),
            "non_existent_transactions": raw.get("transaccionesInexistente"),
            "start_date": info_fechas.get("fechaInicioActividades"),
            "last_update": info_fechas.get("fechaActualizacion"),
        }
        reps = raw.get("representantesLegales")
        if reps:
            result["legal_representatives"] = reps
        if raw.get("motivoCancelacionSuspension"):
            result["cancellation_reason"] = raw.get("motivoCancelacionSuspension")
        # Aliases canónicos para merge unificado
        # business_name (Supercias) ↔ legal_name (SRI)
        result["business_name_alias"] = result.get("legal_name")
        # legal_status (Supercias) ↔ status (SRI)
        result["legal_status_alias"] = result.get("status")
        # incorporation_date ↔ start_date
        result["incorporation_date_alias"] = result.get("start_date")
        result["_source"] = "sri_http"
        result["_fetched_at"] = datetime.now(timezone.utc).isoformat()
        return result

    # ---- cache helpers ---- #
    def _cache_path(self, ruc: str) -> Optional[Path]:
        if not self.config.save_dir:
            return None
        return self.config.save_dir / f"{ruc}.json"

    def _load_cached(self, ruc: str) -> Optional[Dict[str, Any]]:
        path = self._cache_path(ruc)
        if not path or not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None
        if data.get("error"):
            return None
        # TTL check
        ttl = self.config.cache_ttl_seconds
        if ttl and ttl > 0:
            fetched_at = data.get("_fetched_at")
            if fetched_at:
                try:
                    dt = datetime.fromisoformat(fetched_at)
                    age = (datetime.now(timezone.utc) - dt).total_seconds()
                    if age > ttl:
                        self.logger.debug(
                            "[sri-http] cache expired ruc=%s age=%.1fs ttl=%ss",
                            ruc,
                            age,
                            ttl,
                        )
                        return None
                except Exception:
                    return None
        return data

    def _save_cache(self, ruc: str, data: Dict[str, Any]) -> None:
        path = self._cache_path(ruc)
        if not path:
            return
        try:
            # Evitar guardar caché de errores
            if data.get("error"):
                self.logger.debug(
                    "[sri-http] skip cache (error=%s) ruc=%s", data.get("error"), ruc
                )
                return
            if self.config.embed_fetched_at and "_fetched_at" not in data:
                data["_fetched_at"] = datetime.now(timezone.utc).isoformat()
            path.write_text(
                json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        except Exception as e:  # pragma: no cover
            self.logger.debug(
                "[sri-http] no se pudo guardar cache ruc=%s err=%s", ruc, e
            )


__all__ = ["SRIHTTPClient"]
