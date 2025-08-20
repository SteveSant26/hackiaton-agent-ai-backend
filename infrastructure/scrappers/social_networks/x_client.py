from __future__ import annotations

from typing import Any, Dict, Optional

from domain.entities.social_footprint import SocialFootprint

from .base import ScrapingDogHTTPClient


class XClient(ScrapingDogHTTPClient):
    platform = "x"
    # ScrapingDog suele exponer perfiles de Twitter como 'twitter/profile'
    endpoint_path = "twitter/profile"

    def _parse_number(self, v: Optional[Any]) -> Optional[int]:
        if v is None:
            return None
        if isinstance(v, (int, float)):
            return int(v)
        try:
            s = str(v).strip().upper().replace(",", "")
            if s.endswith("M"):
                return int(float(s[:-1]) * 1_000_000)
            if s.endswith("K"):
                return int(float(s[:-1]) * 1_000)
            return int(float(s))
        except Exception:
            return None

    def _map_to_footprint(self, identifier: str, payload: Dict[str, Any]) -> SocialFootprint:
        # Ajustamos a campos comunes; distintos proveedores usan nombres distintos
        username = payload.get("username") or payload.get("screen_name") or identifier
        display_name = payload.get("name") or payload.get("title")
        verified = bool(payload.get("verified") or payload.get("is_verified", False))
        followers = (
            self._parse_number(payload.get("followers_count")
                               or payload.get("followers")
                               or payload.get("followersCount"))
        )
        following = (
            self._parse_number(payload.get("friends_count")
                               or payload.get("following")
                               or payload.get("followingCount"))
        )
        description = payload.get("description") or payload.get("bio")
        profile_url = payload.get("url") or (f"https://x.com/{username}" if username else None)

        data = {
            "username": username,
            "display_name": display_name,
            "verified": verified,
            "followers": followers,
            "following": following,
            "description": description,
            "profile_url": profile_url,
        }
        return SocialFootprint(platform=self.platform, identifier=identifier, ok=True, error=None, data=data)


__all__ = ["XClient"]
