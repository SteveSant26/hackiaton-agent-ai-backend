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
                result = int(float(s[:-1]) * 1_000_000)
            elif s.endswith("K"):
                result = int(float(s[:-1]) * 1_000)
            else:
                result = int(float(s))
            self.logger.debug(f"Parsed X/Twitter number '{v}' -> {result}")
            return result
        except Exception as e:
            self.logger.warning(f"Could not parse X/Twitter number '{v}': {e}")
            return None

    def _map_to_footprint(self, identifier: str, payload: Dict[str, Any]) -> SocialFootprint:
        # Ajustamos a campos comunes; distintos proveedores usan nombres distintos
        self.logger.info(f"Mapping X/Twitter data for identifier: {identifier}")
        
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

        self.logger.debug(f"X/Twitter profile processed: @{username}, verified={verified}, followers={followers}, following={following}")

        data = {
            "username": username,
            "display_name": display_name,
            "verified": verified,
            "followers": followers,
            "following": following,
            "description": description,
            "profile_url": profile_url,
        }
        self.logger.debug(f"X/Twitter footprint mapped successfully for {identifier}")
        return SocialFootprint(platform=self.platform, identifier=identifier, ok=True, error=None, data=data)


__all__ = ["XClient"]
