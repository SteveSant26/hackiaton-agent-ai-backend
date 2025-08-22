from __future__ import annotations

from typing import Any, Dict, Optional

from domain.entities.social_footprint import SocialFootprint

from .base import ScrapingDogHTTPClient


class XClient(ScrapingDogHTTPClient):
    platform = "x"
    endpoint_path = "x/profile"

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
        except Exception as e:
            self.logger.warning(f"Could not parse X/Twitter number '{v}': {e}")
            return None

    # --- NUEVO: extrae un "user plano" sin importar el formato del payload ---
    def _extract_user_flat(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(payload, dict):
            return {}

        # Formato A: { "user": { ...campos... } }
        if "user" in payload and isinstance(payload["user"], dict):
            u = payload["user"]
            return {
                "rest_id": u.get("rest_id") or u.get("id"),
                "profile_handle": u.get("profile_handle") or u.get("username") or u.get("screen_name"),
                "profile_name": u.get("profile_name") or u.get("name"),
                "is_blue_verified": bool(u.get("is_blue_verified")),
                "verified": bool(u.get("verified")),
                "followers_count": u.get("followers_count"),
                "following_count": u.get("following_count"),
                "description": u.get("description") or u.get("bio"),
                "profile_url": u.get("profile_url"),
                "likes_count": u.get("likes_count"),
                "listed_count": u.get("listed_count"),
                "statuses_count": u.get("statuses_count"),
                "location": u.get("location"),
                "media_count": u.get("media_count"),
                "pinned_tweet_ids_str": u.get("pinned_tweet_ids_str") or [],
                "profile_picture": u.get("profile_picture"),
            }

        # Formato B: GraphQL → data.tweetResult.result.core.user_results.result
        try:
            result = (
                payload.get("data", {})
                .get("tweetResult", {})
                .get("result", {})
                .get("core", {})
                .get("user_results", {})
                .get("result", {})
            )
            if isinstance(result, dict):
                legacy = result.get("legacy", {}) if isinstance(result.get("legacy", {}), dict) else {}
                return {
                    "rest_id": result.get("rest_id") or result.get("id"),
                    "profile_handle": legacy.get("screen_name"),
                    "profile_name": legacy.get("name"),
                    "is_blue_verified": bool(result.get("is_blue_verified")),
                    "verified": bool(legacy.get("verified")),
                    "followers_count": legacy.get("followers_count"),
                    "following_count": legacy.get("friends_count"),
                    "description": legacy.get("description"),
                    "profile_url": legacy.get("url"),  # suele ser un t.co; construiremos url pública abajo
                    "likes_count": legacy.get("favourites_count"),
                    "listed_count": legacy.get("listed_count"),
                    "statuses_count": legacy.get("statuses_count"),
                    "location": legacy.get("location"),
                    "media_count": legacy.get("media_count"),
                    "pinned_tweet_ids_str": legacy.get("pinned_tweet_ids_str") or [],
                    "profile_picture": legacy.get("profile_image_url_https"),
                }
        except Exception:
            self.logger.debug(
                f"[{self.platform}] Error extrayendo usuario desde GraphQL payload",
                exc_info=True,
            )

        return {}

    def _map_to_footprint(
        self, identifier: str, payload: Dict[str, Any]
    ) -> SocialFootprint:
        self.logger.info(f"Mapping X/Twitter data for identifier: {identifier}")

        u = self._extract_user_flat(payload)

        if not u:
            # cuando el upstream devuelve "not found" u otro formato inesperado
            msg = None
            if isinstance(payload, dict):
                msg = payload.get("message")
            self.logger.warning(f"[{self.platform}] No user found in payload for {identifier} | msg={msg!r}")
            return SocialFootprint(
                platform=self.platform,
                identifier=identifier,
                ok=False,
                error=msg or "x_profile_not_found",
                data={"raw": payload},
            )

        handle = u.get("profile_handle")
        display_name = u.get("profile_name")
        verified = bool(u.get("is_blue_verified") or u.get("verified"))

        followers = self._parse_number(u.get("followers_count"))
        following = self._parse_number(u.get("following_count"))

        description = u.get("description")
        profile_url = u.get("profile_url")
        # Si el profile_url no está en formato público, lo construimos
        if not profile_url and handle:
            profile_url = f"https://x.com/{handle}"

        data = {
            "username": handle,
            "display_name": display_name,
            "verified": verified,
            "followers": followers,
            "following": following,
            "description": description,
            "profile_url": profile_url,
            "id": u.get("rest_id"),
            "likes_count": self._parse_number(u.get("likes_count")),
            "listed_count": self._parse_number(u.get("listed_count")),
            "statuses_count": self._parse_number(u.get("statuses_count")),
            "location": u.get("location"),
            "media_count": self._parse_number(u.get("media_count")),
            "pinned_tweet_ids": u.get("pinned_tweet_ids_str") or [],
            "profile_picture": u.get("profile_picture"),
        }

        self.logger.debug(
            f"X/Twitter profile processed: @{handle}, verified={verified}, "
            f"followers={followers}, following={following}"
        )

        return SocialFootprint(
            platform=self.platform,
            identifier=identifier,
            ok=True,
            error=None,
            data=data,
        )

    def _build_params(self, identifier: str) -> Dict[str, Any]:
        self.logger.debug(f"[{self.platform}] Construyendo params para {identifier}")
        # ScrapingDog para X usa 'profileId' (handle)
        return {"profileId": identifier}
