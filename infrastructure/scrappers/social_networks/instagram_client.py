from __future__ import annotations

from typing import Any, Dict, List, Optional, Iterable

from domain.entities.social_footprint import SocialFootprint

from .base import ScrapingDogHTTPClient


class InstagramClient(ScrapingDogHTTPClient):
    platform = "instagram"
    endpoint_path = "instagram/profile"

    # ---- pequeños helpers seguros para parsing ----
    @staticmethod
    def _to_int(val: Any) -> Optional[int]:
        try:
            return int(val)
        except Exception:
            return None

    @staticmethod
    def _max_int(values: Iterable[Any]) -> Optional[int]:
        ints = [InstagramClient._to_int(v) for v in values]
        ints = [v for v in ints if v is not None]
        return max(ints) if ints else None

    @staticmethod
    def _avg_int(values: Iterable[Any]) -> Optional[float]:
        ints = [InstagramClient._to_int(v) for v in values]
        ints = [v for v in ints if v is not None]
        return (sum(ints) / len(ints)) if ints else None

    def _map_to_footprint(
        self, identifier: str, payload: Dict[str, Any]
    ) -> SocialFootprint:
        # Señales básicas normalizadas de Instagram
        self.logger.info(f"Mapping Instagram data for identifier: {identifier}")
        followers = self._to_int(payload.get("followers_count")) or 0
        following = self._to_int(payload.get("following_count")) or 0
        domains = self._bio_link_domains(payload.get("bio_links"))

        # Campos extra comunes útiles para el análisis aguas arriba
        bio = payload.get("bio") or None
        full_name = payload.get("full_name") or None
        category_name = payload.get("category_name") or None
        is_verified = bool(payload.get("is_verified"))
        is_private = bool(payload.get("is_private"))
        highlight_reel_count = payload.get("highlight_reel_count")
        try:
            highlight_reel_count = int(highlight_reel_count) if highlight_reel_count is not None else None
        except Exception:
            highlight_reel_count = None

        # Resumen del timeline (si viene)
        videos_info = payload.get("video_timeline") or {}
        videos_count = self._to_int(videos_info.get("count")) if isinstance(videos_info, dict) else None
        last_activity_ts: Optional[int] = None
        avg_video_views: Optional[float] = None
        vids = videos_info.get("videos") if isinstance(videos_info, dict) else None
        if isinstance(vids, list) and vids:
            ts_vals = [v.get("timestamp") for v in vids if isinstance(v, dict)]
            last_activity_ts = self._max_int(ts_vals)
            view_vals = [v.get("video_view_count") for v in vids if isinstance(v, dict)]
            avg_video_views = self._avg_int(view_vals)

        data = {
            "username": payload.get("username"),
            "profile_id": payload.get("profile_id"),
            "full_name": full_name,
            "bio": bio,
            "category_name": category_name,
            "is_verified": is_verified,
            # Duplicado por compatibilidad con el formateador de herramientas
            "verified": is_verified,
            "is_private": is_private,
            "followers": followers,
            "following": following,
            "followers_following_ratio": self._safe_ratio(followers, following),
            "bio_link_domains": domains,
            "bio_links_count": (len(domains) if domains else 0),
            "highlight_reel_count": highlight_reel_count,
            "videos_count": videos_count,
            "last_activity_ts": last_activity_ts,
            "avg_video_views": avg_video_views,
        }
        self.logger.debug(
            f"Instagram footprint data mapped successfully for {identifier}: {len(data)} fields"
        )
        return SocialFootprint(
            platform=self.platform,
            identifier=identifier,
            ok=True,
            error=None,
            data=data,
        )

    def _bio_link_domains(self, bio_links: Any) -> List[str]:
        items = bio_links or []
        self.logger.debug(
            f"Extracting bio link domains from {len(items) if isinstance(items, list) else 0} bio links"
        )
        try:
            import urllib.parse

            domains = {
                urllib.parse.urlparse(
                    (l.get("url") or l.get("lynx_url") or "")
                ).netloc.lower()
                for l in items
                if isinstance(l, dict) and (l.get("url") or l.get("lynx_url"))
            }
            result = sorted(d for d in domains if d)
            self.logger.debug(f"Extracted {len(result)} unique domains from bio links")
            return result
        except Exception as e:
            self.logger.warning(f"Error extracting bio link domains: {e}")
            return []

    def _safe_ratio(
        self, a: Optional[float | int], b: Optional[float | int]
    ) -> Optional[float]:
        try:
            if a is None or b is None or float(b) == 0:
                return None
            return float(a) / float(b)
        except Exception:
            return None


__all__ = ["InstagramClient"]
