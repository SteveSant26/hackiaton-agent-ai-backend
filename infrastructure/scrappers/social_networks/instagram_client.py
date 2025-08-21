from __future__ import annotations

from typing import Any, Dict, List, Optional

from domain.entities.social_footprint import SocialFootprint

from .base import ScrapingDogHTTPClient


class InstagramClient(ScrapingDogHTTPClient):
    platform = "instagram"
    endpoint_path = "instagram/profile"

    def _map_to_footprint(
        self, identifier: str, payload: Dict[str, Any]
    ) -> SocialFootprint:
        # Señales básicas normalizadas de Instagram
        self.logger.info(f"Mapping Instagram data for identifier: {identifier}")
        followers = int(payload.get("followers_count") or 0)
        following = int(payload.get("following_count") or 0)
        domains = self._bio_link_domains(payload.get("bio_links"))

        data = {
            "username": payload.get("username"),
            "profile_id": payload.get("profile_id"),
            "full_name": payload.get("full_name"),
            "is_verified": bool(payload.get("is_verified")),
            "is_private": bool(payload.get("is_private")),
            "followers": followers,
            "following": following,
            "followers_following_ratio": self._safe_ratio(followers, following),
            "bio_link_domains": domains,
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
